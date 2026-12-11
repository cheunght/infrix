"""Account security policies shared by the API and Admin."""

from rest_framework.exceptions import PermissionDenied

from .models import DirectoryIdentity, UserSecurityProfile
from .system_settings import get_local_auth_policy, local_password_expired


PASSWORD_CHANGE_PATHS = frozenset({
    "/api/v1/auth/csrf/", "/api/v1/auth/me/", "/api/v1/auth/change-password/",
    "/api/v1/auth/logout/", "/api/v1/auth/login/", "/api/v1/auth/2fa/verify/",
})

TWO_FACTOR_VERIFIED_KEY = "infrix.two_factor_verified"
REAUTHENTICATION_PATHS = frozenset({
    "/api/v1/auth/csrf/", "/api/v1/auth/login/",
    "/api/v1/auth/logout/", "/api/v1/auth/2fa/verify/",
})
TWO_FACTOR_ENROLLMENT_PATHS = REAUTHENTICATION_PATHS | {
    "/api/v1/auth/change-password/", "/api/v1/auth/2fa/status/",
    "/api/v1/auth/2fa/setup/", "/api/v1/auth/2fa/confirm/",
}


def two_factor_policy_applies(user, *, policy=None) -> bool:
    if not user or not user.is_authenticated:
        return False
    policy = policy or get_local_auth_policy().two_factor_policy
    if policy == "admins":
        from .organization_access import can
        return bool(user.is_superuser or can(user, "organization.manage") or can(user, "settings.manage"))
    if policy == "all_local":
        return not DirectoryIdentity.objects.filter(user_id=user.pk).exists()
    return False


def requires_two_factor_setup(user, *, profile=None, policy=None) -> bool:
    if not two_factor_policy_applies(user, policy=policy):
        return False
    profile = profile or UserSecurityProfile.objects.filter(user_id=user.pk).first()
    return profile is None or not profile.two_factor_enabled


def _two_factor_stamp(profile):
    confirmed_at = profile.two_factor_confirmed_at
    return [profile.user_id, confirmed_at.isoformat() if confirmed_at else None]


def mark_two_factor_verified(request, profile):
    request.session[TWO_FACTOR_VERIFIED_KEY] = _two_factor_stamp(profile)


def has_verified_two_factor(request, profile):
    return request.session.get(TWO_FACTOR_VERIFIED_KEY) == _two_factor_stamp(profile)


def two_factor_challenge_stamp(user, profile):
    return [user.get_session_auth_hash(), _two_factor_stamp(profile)]


def token_matches_two_factor_enrollment(token, profile):
    return (
        profile is not None
        and profile.two_factor_enabled
        and profile.two_factor_confirmed_at is not None
        and token.two_factor_enrollment_at == profile.two_factor_confirmed_at
    )


def requires_password_change(user, *, mark_expired=True):
    if not user or not user.is_authenticated:
        return False
    profile = UserSecurityProfile.objects.filter(user_id=user.pk).first()
    if profile is None:
        return False
    if profile.must_change_password:
        return True
    if local_password_expired(user, profile=profile):
        if mark_expired:
            UserSecurityProfile.objects.filter(pk=profile.pk).update(must_change_password=True)
        return True
    return False


def enforce_api_account_policy(request, user, *, mark_expired=True, token=None):
    if request.path not in PASSWORD_CHANGE_PATHS and requires_password_change(user, mark_expired=mark_expired):
        raise PermissionDenied({
            "detail": "首次登录或密码过期后必须修改密码",
            "code": "password_change_required",
        })
    if request.path in REAUTHENTICATION_PATHS:
        return
    policy_required = two_factor_policy_applies(user)
    profile = UserSecurityProfile.objects.filter(user_id=user.pk).first()
    if profile is None or not profile.two_factor_enabled:
        if not policy_required:
            return
        if request.path in TWO_FACTOR_ENROLLMENT_PATHS or (
            request.path == "/api/v1/auth/me/" and request.method in {"GET", "HEAD", "OPTIONS"}
        ):
            return
        raise PermissionDenied({"detail": "请先完成双重验证绑定", "code": "two_factor_setup_required"})
    if token is not None:
        if not policy_required or token_matches_two_factor_enrollment(token, profile):
            return
        raise PermissionDenied({"detail": "请在验证账号后重新签发 API 令牌", "code": "two_factor_token_renewal_required"})
    if not has_verified_two_factor(request, profile):
        raise PermissionDenied({"detail": "请重新登录并完成双重验证", "code": "two_factor_reauthentication_required"})
