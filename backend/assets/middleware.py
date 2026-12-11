from django.http import JsonResponse

from .maintenance_gate import MaintenanceUnavailable, business_access


class DataScopeContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        import sys
        from .data_scope import _actor, _scope_snapshot
        token = _actor.set(None)
        scope_token = _scope_snapshot.set(None)
        def release_read(error=(None, None, None)):
            snapshot = getattr(request, "_data_scope_read_access", None)
            if snapshot is not None:
                del request._data_scope_read_access
                snapshot.__exit__(*error)
        def release():
            access = getattr(request, "_data_scope_access", None)
            if access is not None:
                del request._data_scope_access
                access.__exit__(None, None, None)
        try:
            response = self.get_response(request)
            # Current streaming endpoints have already authorized/opened an
            # immutable file; SQL-backed JSON/XLSX are materialized here.
            # End the DB snapshot on this thread, retain admission until the
            # file stream closes (including streams consumed by another thread).
            release_read()
            if response.streaming:
                content = response.streaming_content
                def stream():
                    try:
                        yield from content
                    finally:
                        release()
                response.streaming_content = stream()
                response._resource_closers.append(release)
            else:
                release()
            return response
        except BaseException:
            try:
                release_read(sys.exc_info())
            finally:
                release()
            raise
        finally:
            _scope_snapshot.reset(scope_token)
            _actor.reset(token)


class MaintenanceAdmissionMiddleware:
    """Hold admission through authentication, commit callbacks and streaming."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path_info.startswith(("/api/", "/admin/")):
            return self.get_response(request)
        from .web_maintenance import STATUS_PATH
        if request.method == "GET" and STATUS_PATH.fullmatch(request.path_info):
            return self.get_response(request)
        access = business_access()
        try:
            access.__enter__()
        except (MaintenanceUnavailable, OSError):
            response = JsonResponse({
                "detail": "系统正在维护，请稍后重试；恢复未完成时需在服务器处理。",
                "code": "maintenance_in_progress",
            }, status=503)
            response["Retry-After"] = "30"
            return response
        released = False

        def release():
            nonlocal released
            if not released:
                released = True
                access.__exit__(None, None, None)

        try:
            response = self.get_response(request)
            if response.streaming:
                content = response.streaming_content

                def stream():
                    try:
                        yield from content
                    finally:
                        release()

                response.streaming_content = stream()
                response._resource_closers.append(release)
            else:
                release()
            return response
        except BaseException:
            release()
            raise


def touch_session_activity(request) -> None:
    """Refresh the idle-timeout watermark after a fresh login or 2FA completion."""
    import time

    if hasattr(request, "session"):
        request.session[SessionIdleTimeoutMiddleware.SESSION_ACTIVITY_KEY] = int(time.time())


class SessionIdleTimeoutMiddleware:
    """Enforce configurable session idle logout for authenticated browser sessions."""

    SESSION_ACTIVITY_KEY = "infrix.last_activity_ts"
    EXEMPT_PATHS = frozenset({
        "/api/v1/auth/login/",
        "/api/v1/auth/logout/",
        "/api/v1/auth/csrf/",
        "/api/v1/auth/2fa/verify/",
        "/admin/login/",
        "/admin/login/2fa/",
        "/admin/logout/",
    })

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        import time
        from django.contrib.auth import logout
        from django.http import HttpResponseRedirect
        from django.urls import reverse

        is_api = request.path_info.startswith("/api/")
        is_admin = request.path_info.startswith("/admin/")
        if (
            (is_api or is_admin)
            and request.path_info not in self.EXEMPT_PATHS
            and not request.META.get("HTTP_AUTHORIZATION", "").strip()
            and getattr(request, "user", None) is not None
            and request.user.is_authenticated
            and hasattr(request, "session")
        ):
            timeout_minutes = 0
            try:
                from .system_settings import get_local_auth_policy
                timeout_minutes = get_local_auth_policy().session_idle_timeout_minutes
            except Exception:
                timeout_minutes = 0
            if timeout_minutes > 0:
                now = int(time.time())
                last_activity = request.session.get(self.SESSION_ACTIVITY_KEY)
                if isinstance(last_activity, (int, float)) and now - int(last_activity) >= timeout_minutes * 60:
                    logout(request)
                    if is_admin:
                        return HttpResponseRedirect(reverse("admin:login"))
                    return JsonResponse(
                        {
                            "detail": "登录会话已因长时间无操作自动退出，请重新登录",
                            "code": "session_idle_expired",
                        },
                        status=401,
                    )
                if not isinstance(last_activity, (int, float)) or now - int(last_activity) >= 30:
                    request.session[self.SESSION_ACTIVITY_KEY] = now
        return self.get_response(request)
