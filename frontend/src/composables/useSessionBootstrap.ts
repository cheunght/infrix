import { ref, type Ref } from "vue";
import type { RouteLocationNormalizedLoaded, RouteLocationRaw, Router } from "vue-router";
import { isAbortError } from "../api";

export interface UseSessionBootstrapOptions {
  route: RouteLocationNormalizedLoaded;
  router: Router;
  authChecked: Ref<boolean>;
  authenticated: Ref<boolean>;
  bootstrapError: Ref<boolean>;
  passwordChangeRequired: Ref<boolean>;
  hasBusinessCapability: Readonly<Ref<boolean>>;
  accessDenied: Ref<boolean>;
  sidebarCollapsed: Ref<boolean>;
  canUseSystemSettings: (capability: string) => boolean;
  loadCsrf: (signal?: AbortSignal) => Promise<unknown>;
  checkAuth: (signal?: AbortSignal) => Promise<unknown>;
  loadSystemSettings: () => Promise<unknown>;
  applySystemSettingsDefaults: () => void;
  routeIsAllowed: () => boolean;
  firstAllowedRoute: () => RouteLocationRaw | null;
  syncRouteState: () => boolean | Promise<unknown>;
  loadPage: (systemSettingsAlreadyLoaded?: boolean) => Promise<void>;
  openActiveSidebarSubmenu: () => void;
  resetMainScroll: () => void;
}

export function useSessionBootstrap(options: UseSessionBootstrapOptions) {
  const {
    route,
    router,
    authChecked,
    authenticated,
    bootstrapError,
    passwordChangeRequired,
    hasBusinessCapability,
    accessDenied,
    sidebarCollapsed,
    canUseSystemSettings,
    loadCsrf,
    checkAuth,
    loadSystemSettings,
    applySystemSettingsDefaults,
    routeIsAllowed,
    firstAllowedRoute,
    syncRouteState,
    loadPage,
    openActiveSidebarSubmenu,
    resetMainScroll,
  } = options;

  const sessionRouteReady = ref(false);
  const bootstrapLoading = ref(false);
  let bootstrapAttemptId = 0;
  let bootstrapController: AbortController | null = null;

  async function bootstrapApplication(signal: AbortSignal) {
    if (canUseSystemSettings("settings.view")) await loadSystemSettings();
    if (signal.aborted || !authenticated.value) return;
    applySystemSettingsDefaults();

    const fallback = routeIsAllowed() ? null : firstAllowedRoute();
    if (fallback && router.resolve(fallback).fullPath !== route.fullPath) {
      await router.replace(fallback);
    }
    if (signal.aborted || !authenticated.value) return;

    accessDenied.value = !routeIsAllowed();
    if (!accessDenied.value) {
      const initialPath = route.fullPath;
      const normalization = syncRouteState();
      if (typeof normalization !== "boolean") {
        await normalization;
        if (signal.aborted || !authenticated.value) return;
        accessDenied.value = !routeIsAllowed();
        if (!accessDenied.value && route.fullPath !== initialPath) syncRouteState();
      }
    }
    const firstPageLoad = accessDenied.value ? undefined : loadPage(true);
    sessionRouteReady.value = true;
    if (!accessDenied.value && !sidebarCollapsed.value) openActiveSidebarSubmenu();
    await firstPageLoad;
  }

  function beginBootstrapAttempt() {
    bootstrapController?.abort();
    const controller = new AbortController();
    bootstrapController = controller;
    const id = ++bootstrapAttemptId;
    bootstrapLoading.value = true;
    bootstrapError.value = false;
    sessionRouteReady.value = false;
    return { id, controller };
  }

  function isCurrentBootstrapAttempt(id: number, controller: AbortController) {
    return id === bootstrapAttemptId && bootstrapController === controller && !controller.signal.aborted;
  }

  function recordBootstrapFailure(id: number, controller: AbortController, error: unknown) {
    if (isCurrentBootstrapAttempt(id, controller) && !isAbortError(error)) {
      bootstrapError.value = true;
    }
  }

  function finishBootstrapAttempt(id: number, controller: AbortController) {
    if (id !== bootstrapAttemptId || bootstrapController !== controller) return;
    bootstrapLoading.value = false;
    bootstrapController = null;
  }

  function resetBootstrapState() {
    bootstrapController?.abort();
    bootstrapController = null;
    bootstrapAttemptId += 1;
    bootstrapLoading.value = false;
    bootstrapError.value = false;
  }

  async function loadAuthenticatedApplication(id: number, controller: AbortController) {
    try {
      await bootstrapApplication(controller.signal);
    } catch (error) {
      recordBootstrapFailure(id, controller, error);
    }
  }

  async function bootstrapAuthenticatedSession() {
    const attempt = beginBootstrapAttempt();
    try {
      await loadAuthenticatedApplication(attempt.id, attempt.controller);
    } finally {
      finishBootstrapAttempt(attempt.id, attempt.controller);
    }
  }

  async function runInitialBootstrap() {
    const attempt = beginBootstrapAttempt();
    authChecked.value = false;
    try {
      await loadCsrf(attempt.controller.signal);
      if (!isCurrentBootstrapAttempt(attempt.id, attempt.controller)) return;
      await checkAuth(attempt.controller.signal);
      if (!isCurrentBootstrapAttempt(attempt.id, attempt.controller)) return;
      authChecked.value = true;
      if (authenticated.value && !passwordChangeRequired.value && hasBusinessCapability.value) {
        resetMainScroll();
        await loadAuthenticatedApplication(attempt.id, attempt.controller);
      }
    } catch (error) {
      recordBootstrapFailure(attempt.id, attempt.controller, error);
    } finally {
      if (isCurrentBootstrapAttempt(attempt.id, attempt.controller)) {
        authChecked.value = true;
        finishBootstrapAttempt(attempt.id, attempt.controller);
      }
    }
  }

  function retryBootstrap() {
    if (bootstrapLoading.value) return;
    void runInitialBootstrap();
  }

  return {
    sessionRouteReady,
    bootstrapLoading,
    bootstrapError,
    bootstrapAuthenticatedSession,
    runInitialBootstrap,
    retryBootstrap,
    resetBootstrapState,
  };
}
