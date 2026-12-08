import { onScopeDispose, ref, watch, type Ref } from "vue";
import { revisionHeaders } from "../revision";
import { ApiError, isAbortError } from "../api";
import {
  fieldErrorsToText,
  normalizeApiError,
  clearFieldError,
  type ActionMessageType,
} from "../error-handling";
import type { RequestFn } from "../page-context";
import { i18n, loadLocaleMessages, normalizeLocale, type Locale } from "../i18n";
import type { AuthSource } from "../types";
import type { AuthorizationSnapshot } from "../types";
import { emptyAuthorizationSnapshot, normalizeAuthorizationSnapshot } from "./useAuthorization";

export interface AuthDeps {
  request: RequestFn;
  loadCsrf: (signal?: AbortSignal) => Promise<void>;
  routerReplace: (location: string) => Promise<unknown>;
  bootstrapApplication: () => Promise<void>;
  bootstrapError: Ref<boolean>;
  resetBootstrap: () => void;
  authenticated: Ref<boolean>;
  passwordChangeRequired: Ref<boolean>;
  twoFactorSetupRequired: Ref<boolean>;
  authSource: Ref<AuthSource>;
  authorization: Ref<AuthorizationSnapshot>;
  hasBusinessCapability: Ref<boolean>;
  userName: Ref<string>;
  username: Ref<string>;
  password: Ref<string>;
  loginError: Ref<string>;
  twoFactorRequired: Ref<boolean>;
  twoFactorCode: Ref<string>;
  twoFactorVerifying: Ref<boolean>;
  twoFactorError: Ref<string>;
  showPasswordModal: Ref<boolean>;
  passwordForm: Ref<{ old_password: string; new_password: string; confirm_password: string }>;
  passwordSaving: Ref<boolean>;
  passwordError: Ref<string>;
  passwordFormErrors: Ref<Record<string, string>>;
  showProfileModal: Ref<boolean>;
  profileForm: Ref<{ first_name: string; last_name: string; email: string; locale: Locale }>;
  profileLoading: Ref<boolean>;
  profileSaving: Ref<boolean>;
  profileError: Ref<string>;
  profileFormErrors: Ref<Record<string, string>>;
  userIsActive: Ref<boolean>;
  lastLogin: Ref<string | null>;
  actionMessage: Ref<string>;
  actionMessageType: Ref<ActionMessageType | null>;
  locale: Ref<Locale>;
  setLocale: (value: unknown, persist?: boolean) => Locale;
}

type AuthPayload = {
  id?: number;
  revision?: number;
  username: string;
  display_name: string;
  first_name?: string;
  last_name?: string;
  email?: string;
  is_staff: boolean;
  is_active?: boolean;
  authorization: AuthorizationSnapshot;
  auth_source?: AuthSource;
  directory_provider?: string | null;
  directory_login_identifier?: string | null;
  directory_last_seen_at?: string | null;
  password_change_required: boolean;
  two_factor_required?: boolean;
  two_factor_enabled?: boolean;
  two_factor_setup_required?: boolean;
  last_login?: string | null;
  locale?: string;
};

export function useAuth(deps: AuthDeps) {
  const accountId = ref<number>();
  const profileRevision = ref<number>();
  const loggingIn = ref(false);
  const { twoFactorSetupRequired } = deps;
  let disposed = false;
  onScopeDispose(() => { disposed = true; }, true);
  function setActionMessage(message: string, type: ActionMessageType = "success") {
    deps.actionMessageType.value = type;
    deps.actionMessage.value = message;
  }

  function errorMessage(error: unknown, fallback: string) {
    const normalized = normalizeApiError(error);
    const localizedErrorKeys: Record<string, string> = {
      invalid_two_factor_code: "security.twoFactorInvalidCode",
      two_factor_session_expired: "security.twoFactorSessionExpired",
      two_factor_locked: "security.twoFactorLocked",
      two_factor_unavailable: "security.twoFactorUnavailable",
      two_factor_not_configured: "security.twoFactorNotConfigured",
    };
    const localizedKey = normalized.code ? localizedErrorKeys[normalized.code] : undefined;
    if (localizedKey && i18n.global.te(localizedKey)) return String(i18n.global.t(localizedKey));
    return normalized.kind === "unknown" ? fallback : normalized.message;
  }

  function setActionError(error: unknown, fallback: string): string {
    const message = errorMessage(error, fallback);
    setActionMessage(message, "error");
    return message;
  }

  function watchFieldErrors<T extends object>(
    form: Ref<T>,
    errors: Ref<Record<string, string>>,
    fields: readonly string[],
  ) {
    for (const field of fields) {
      watch(
        () => (form.value as Record<string, unknown>)[field],
        () => {
          if (errors.value[field]) errors.value = clearFieldError(errors.value, field);
        },
      );
    }
  }

  watchFieldErrors(deps.profileForm, deps.profileFormErrors, ["first_name", "last_name", "email"]);
  watchFieldErrors(deps.passwordForm, deps.passwordFormErrors, ["old_password", "new_password", "confirm_password"]);

  function resetPasswordState() {
    deps.passwordForm.value = { old_password: "", new_password: "", confirm_password: "" };
    deps.passwordError.value = "";
    deps.passwordFormErrors.value = {};
  }

  function openPasswordModal() {
    if (deps.authSource.value === "ldap") return;
    resetPasswordState();
    deps.showPasswordModal.value = true;
  }

  async function applyAuthPayload(user: AuthPayload, signal?: AbortSignal) {
    const locale = await loadLocaleMessages(user.locale || deps.locale.value);
    if (disposed || signal?.aborted) throw new DOMException("Session ended", "AbortError");
    // Apply the loaded language before publishing the session to the shell.
    deps.setLocale(locale);
    accountId.value = user.id;
    profileRevision.value = user.revision;
    deps.username.value = user.username;
    deps.userName.value = user.display_name;
    deps.profileForm.value = {
      first_name: user.first_name || "",
      last_name: user.last_name || "",
      email: user.email || "",
      locale,
    };
    deps.userIsActive.value = user.is_active !== false;
    deps.lastLogin.value = user.last_login || null;
    deps.authorization.value = normalizeAuthorizationSnapshot(user.authorization);
    deps.authSource.value = user.auth_source === "ldap" ? "ldap" : "local";
    deps.passwordChangeRequired.value = Boolean(user.password_change_required);
    twoFactorSetupRequired.value = Boolean(user.two_factor_setup_required);
    deps.authenticated.value = true;
  }

  function clearSessionIdentity() {
    deps.authenticated.value = false;
    deps.authorization.value = emptyAuthorizationSnapshot();
    deps.authSource.value = "local";
    deps.userName.value = "";
    deps.username.value = "";
    accountId.value = undefined;
    deps.userIsActive.value = false;
    deps.lastLogin.value = null;
    deps.passwordChangeRequired.value = false;
    twoFactorSetupRequired.value = false;
    deps.twoFactorRequired.value = false;
    deps.twoFactorCode.value = "";
    deps.twoFactorError.value = "";
    deps.showPasswordModal.value = false;
    deps.showProfileModal.value = false;
    deps.profileForm.value = { first_name: "", last_name: "", email: "", locale: deps.locale.value };
    deps.profileError.value = "";
    deps.profileFormErrors.value = {};
    resetPasswordState();
  }

  async function checkAuth(signal?: AbortSignal) {
    try {
      const user = await deps.request<AuthPayload & { username: string }>(
        "/auth/me/",
        signal ? { signal } : undefined,
      );
      await applyAuthPayload(user, signal);
      if (deps.passwordChangeRequired.value) openPasswordModal();
    } catch (error) {
      if (isAbortError(error)) return;
      // DRF's session authentication returns 403 when an unauthenticated
      // request has no authentication challenge header.  `/auth/me/` is the
      // session probe, so both 401 and 403 mean that the browser simply needs
      // to return to the login screen; neither should blank the application
      // behind the bootstrap error page.
      if (!(error instanceof ApiError) || (error.status !== 401 && error.status !== 403)) throw error;
      clearSessionIdentity();
    }
  }

  async function finishLogin(user: AuthPayload) {
    deps.password.value = "";
    await applyAuthPayload(user);
    deps.twoFactorRequired.value = false;
    deps.twoFactorCode.value = "";
    await deps.loadCsrf();
    if (deps.passwordChangeRequired.value) {
      openPasswordModal();
      return;
    }
    if (twoFactorSetupRequired.value || !deps.hasBusinessCapability.value) return;
    await deps.bootstrapApplication();
  }

  async function login() {
    if (loggingIn.value) return;
    loggingIn.value = true;
    deps.loginError.value = "";
    deps.twoFactorError.value = "";
    deps.twoFactorRequired.value = false;
    deps.twoFactorCode.value = "";
    deps.bootstrapError.value = false;
    let sessionEstablished = false;
    try {
      await deps.loadCsrf();
      const user = await deps.request<AuthPayload>("/auth/login/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: deps.username.value, password: deps.password.value }),
      });
      if (user.two_factor_required) {
        deps.twoFactorRequired.value = true;
        deps.twoFactorCode.value = "";
        deps.password.value = "";
        return;
      }
      sessionEstablished = true;
      await finishLogin(user);
    } catch (error) {
      if (isAbortError(error)) return;
      if (sessionEstablished) {
        deps.bootstrapError.value = true;
        return;
      }
      const normalized = normalizeApiError(error);
      const loginMessage = normalized.kind === "unknown"
        ? normalized.nonFieldErrors[0] || i18n.global.t("auth.loginFailed")
        : normalized.message;
      if (error instanceof ApiError && error.status === 429) {
        const details = error.details as { retry_after?: number } | undefined;
        const retryAfter = Number(details?.retry_after || 0);
        const minutes = retryAfter ? Math.ceil(retryAfter / 60) : 0;
        deps.loginError.value = minutes
          ? `${loginMessage} ${i18n.global.t("auth.loginRetryAfter", { minutes })}`
          : loginMessage;
      } else {
        deps.loginError.value = loginMessage;
      }
    } finally {
      loggingIn.value = false;
    }
  }

  async function verifyTwoFactor() {
    if (deps.twoFactorVerifying.value) return;
    deps.twoFactorVerifying.value = true;
    deps.twoFactorError.value = "";
    deps.bootstrapError.value = false;
    let sessionEstablished = false;
    try {
      await deps.loadCsrf();
      const user = await deps.request<AuthPayload>("/auth/2fa/verify/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: deps.twoFactorCode.value.trim() }),
      });
      sessionEstablished = true;
      await finishLogin(user);
    } catch (error) {
      if (isAbortError(error)) return;
      if (sessionEstablished) {
        deps.bootstrapError.value = true;
        return;
      }
      deps.twoFactorError.value = errorMessage(error, i18n.global.t("auth.twoFactorVerifyFailed"));
    } finally {
      deps.twoFactorVerifying.value = false;
    }
  }

  function cancelTwoFactor() {
    deps.twoFactorRequired.value = false;
    deps.twoFactorCode.value = "";
    deps.twoFactorError.value = "";
    deps.password.value = "";
  }

  async function logout() {
    try {
      await deps.request("/auth/logout/", { method: "POST" });
    } finally {
      deps.resetBootstrap();
      deps.authenticated.value = false;
      deps.authorization.value = emptyAuthorizationSnapshot();
      deps.authSource.value = "local";
      deps.userName.value = "";
      deps.username.value = "";
      deps.passwordChangeRequired.value = false;
      deps.twoFactorRequired.value = false;
      deps.twoFactorCode.value = "";
      deps.twoFactorError.value = "";
      deps.showPasswordModal.value = false;
      resetPasswordState();
      deps.showProfileModal.value = false;
      deps.profileForm.value = { first_name: "", last_name: "", email: "", locale: deps.locale.value };
      deps.userIsActive.value = false;
      deps.lastLogin.value = null;
      await deps.routerReplace("/");
    }
  }

  async function loadProfile() {
    if (deps.profileLoading.value) return false;
    deps.profileLoading.value = true;
    deps.profileError.value = "";
    try {
      const user = await deps.request<AuthPayload>("/auth/me/");
      await applyAuthPayload(user);
      return true;
    } catch (error) {
      if (isAbortError(error)) return false;
      deps.profileError.value = errorMessage(error, i18n.global.t("auth.profileLoadFailed"));
      return false;
    } finally {
      deps.profileLoading.value = false;
    }
  }

  async function saveProfile() {
    if (deps.profileSaving.value) return false;
    deps.profileSaving.value = true;
    deps.profileFormErrors.value = {};
    const form = deps.profileForm.value;
    form.first_name = form.first_name.trim();
    form.last_name = form.last_name.trim();
    form.email = form.email.trim();
    form.locale = normalizeLocale(form.locale);
    try {
      const user = await deps.request<AuthPayload>("/auth/me/", {
        method: "PATCH",
        headers: revisionHeaders({revision:profileRevision.value}),
        body: JSON.stringify({
          first_name: form.first_name,
          last_name: form.last_name,
          email: form.email,
          locale: form.locale,
        }),
      });
      await applyAuthPayload(user);
      deps.showProfileModal.value = false;
      setActionMessage(i18n.global.t("auth.profileSaved"));
      return true;
    } catch (error) {
      if (isAbortError(error)) return false;
      const normalized = normalizeApiError(error);
      deps.profileFormErrors.value = fieldErrorsToText(
        normalized.fieldErrors,
        ["first_name", "last_name", "email"],
      );
      setActionError(error, i18n.global.t("auth.profileSaveFailed"));
      return false;
    } finally {
      deps.profileSaving.value = false;
    }
  }

  async function saveLocalePreference(locale: Locale) {
    const revision = profileRevision.value;
    const previousLocale = deps.profileForm.value.locale;
    deps.profileForm.value.locale = locale;
    try {
      const user = await deps.request<AuthPayload>("/auth/me/", {
        method: "PATCH",
        headers: revisionHeaders({ revision }),
        body: JSON.stringify({ locale }),
      });
      if (disposed || !deps.authenticated.value) return false;
      // Keep profile drafts, and let a newer profile load/save win over this
      // reply rather than pairing its version with an older locale.
      if (profileRevision.value === revision) {
        profileRevision.value = user.revision;
        deps.profileForm.value.locale = normalizeLocale(user.locale || locale);
      }
      deps.setLocale(deps.profileForm.value.locale);
      return true;
    } catch {
      if (disposed || !deps.authenticated.value) return false;
      if (profileRevision.value === revision) deps.profileForm.value.locale = previousLocale;
      deps.setLocale(deps.profileForm.value.locale);
      setActionMessage(i18n.global.t("auth.languageSaveFailed"), "error");
      return false;
    }
  }

  async function changePassword() {
    if (deps.passwordSaving.value) return;
    deps.passwordSaving.value = true;
    deps.passwordError.value = "";
    deps.passwordFormErrors.value = {};
    try {
      const wasRequired = deps.passwordChangeRequired.value;
      await deps.request("/auth/change-password/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          old_password: deps.passwordForm.value.old_password,
          new_password: deps.passwordForm.value.new_password,
          confirm_password: deps.passwordForm.value.confirm_password,
        }),
      });
      deps.showPasswordModal.value = false;
      deps.passwordChangeRequired.value = false;
      deps.passwordError.value = "";
      deps.passwordForm.value = { old_password: "", new_password: "", confirm_password: "" };
      setActionMessage(i18n.global.t("auth.passwordChanged"));
      if (wasRequired && !twoFactorSetupRequired.value) await deps.bootstrapApplication();
    } catch (error) {
      const normalized = normalizeApiError(error);
      deps.passwordFormErrors.value = fieldErrorsToText(
        normalized.fieldErrors,
        ["old_password", "new_password", "confirm_password"],
      );
      deps.passwordError.value = errorMessage(error, i18n.global.t("auth.passwordChangeFailed"));
    } finally {
      deps.passwordSaving.value = false;
    }
  }

  return {
    accountId,
    checkAuth,
    login,
    loggingIn,
    verifyTwoFactor,
    cancelTwoFactor,
    logout,
    loadProfile,
    saveProfile,
    saveLocalePreference,
    changePassword,
    openPasswordModal,
  };
}
