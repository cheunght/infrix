<script setup lang="ts">
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { CopyDocument, Delete, Iphone, Key, Lock } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { ElMessageBox } from "element-plus/es/components/message-box/index.mjs";
import QRCode from "qrcode";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";
import { normalizeApiError } from "../error-handling";
import { formatSystemDate, formatSystemDateTime, systemDateKey, systemDatePickerFormat } from "../system-settings";
import type { RequestFn } from "../page-context";

type TwoFactorStatus = {
  enabled: boolean;
  configured: boolean;
  enforced?: boolean;
};

type TwoFactorSetupResponse = TwoFactorStatus & {
  secret: string;
  provisioning_uri: string;
};

type ApiToken = {
  id: number;
  name: string;
  token_prefix: string;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  status: "active" | "expired" | "revoked" | "renewal_required";
  created_at: string;
};

type CreatedApiToken = ApiToken & { token: string };

const props = withDefaults(
  defineProps<{
    request: RequestFn;
    active: boolean;
    authSource?: "local" | "ldap";
    enrollmentRequired?: boolean;
  }>(),
  {
    authSource: "local",
  },
);

const emit = defineEmits<{
  "change-password": [];
  "two-factor-enabled": [];
}>();

const { t } = useI18n();
const status = ref<TwoFactorStatus>({ enabled: false, configured: false });
const loading = ref(false);
const loadError = ref("");
const setupSecret = ref("");
const setupQr = ref("");
const setupCode = ref("");
const setupBusy = ref(false);
const disableBusy = ref(false);
const disableCode = ref("");
const disablePassword = ref("");
const twoFactorExpanded = ref(false);
const tokens = ref<ApiToken[]>([]);
const tokenLoading = ref(false);
const tokenError = ref("");
const tokenName = ref("");
const tokenExpires = ref<string | null>(null);
const tokenNeverExpires = ref(false);
const tokenCreateBusy = ref(false);
const tokenListExpanded = ref(false);
const tokenCreateExpanded = ref(false);
const oneTimeToken = ref("");
let loadRequestId = 0;

function errorText(error: unknown, fallback: string): string {
  const normalized = normalizeApiError(error);
  const localizedErrorKeys: Record<string, string> = {
    invalid_two_factor_code: "security.twoFactorInvalidCode",
    invalid_current_password: "security.invalidCurrentPassword",
    two_factor_unavailable: "security.twoFactorUnavailable",
    two_factor_not_configured: "security.twoFactorNotConfigured",
    two_factor_already_enabled: "security.twoFactorAlreadyEnabled",
    two_factor_locked: "security.twoFactorLocked",
    authentication_service_unavailable: "security.authServiceUnavailable",
  };
  const localizedKey = normalized.code ? localizedErrorKeys[normalized.code] : undefined;
  if (localizedKey && t(localizedKey) !== localizedKey) return String(t(localizedKey));
  return normalized.kind === "unknown" ? fallback : normalized.message;
}

async function loadTokens() {
  tokenLoading.value = true;
  tokenError.value = "";
  try {
    tokens.value = await props.request<ApiToken[]>("/auth/api-tokens/");
  } catch (error) {
    tokenError.value = errorText(error, t("security.apiTokenLoadFailed"));
  } finally {
    tokenLoading.value = false;
  }
}

async function load() {
  if (!props.active || loading.value) return;
  const requestId = ++loadRequestId;
  loading.value = true;
  loadError.value = "";
  try {
    const [nextStatus, nextTokens] = await Promise.all([
      props.request<TwoFactorStatus>("/auth/2fa/status/"),
      props.enrollmentRequired ? [] : props.request<ApiToken[]>("/auth/api-tokens/"),
    ]);
    if (requestId !== loadRequestId) return;
    status.value = nextStatus;
    tokens.value = nextTokens;
    tokenError.value = "";
  } catch (error) {
    if (requestId !== loadRequestId) return;
    loadError.value = errorText(error, t("security.securityLoadFailed"));
  } finally {
    if (requestId === loadRequestId) loading.value = false;
  }
}

function resetSetup(collapse = false) {
  setupSecret.value = "";
  setupQr.value = "";
  setupCode.value = "";
  disableCode.value = "";
  disablePassword.value = "";
  if (collapse) twoFactorExpanded.value = false;
}

async function startTwoFactorSetup() {
  if (setupBusy.value) return;
  twoFactorExpanded.value = true;
  setupBusy.value = true;
  try {
    const response = await props.request<TwoFactorSetupResponse>("/auth/2fa/setup/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
    setupSecret.value = response.secret;
    setupQr.value = await QRCode.toDataURL(response.provisioning_uri, {
      errorCorrectionLevel: "M",
      margin: 1,
      width: 168,
    });
    setupCode.value = "";
    status.value = response;
  } catch (error) {
    ElMessage.error(errorText(error, t("security.securitySetupFailed")));
  } finally {
    setupBusy.value = false;
  }
}

async function confirmTwoFactor() {
  if (setupBusy.value || setupCode.value.trim().length !== 6) return;
  setupBusy.value = true;
  try {
    const response = await props.request<TwoFactorStatus>("/auth/2fa/confirm/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: setupCode.value.trim() }),
    });
    status.value = response;
    resetSetup(true);
    ElMessage.success(t("security.twoFactorEnabledMessage"));
    emit("two-factor-enabled");
  } catch (error) {
    ElMessage.error(errorText(error, t("security.securityConfirmFailed")));
  } finally {
    setupBusy.value = false;
  }
}

async function disableTwoFactor() {
  if (disableBusy.value || !disablePassword.value || disableCode.value.trim().length !== 6) return;
  disableBusy.value = true;
  try {
    const response = await props.request<TwoFactorStatus>("/auth/2fa/disable/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: disableCode.value.trim(), password: disablePassword.value }),
    });
    status.value = response;
    resetSetup(true);
    ElMessage.success(t("security.twoFactorDisabledMessage"));
  } catch (error) {
    ElMessage.error(errorText(error, t("security.securityDisableFailed")));
  } finally {
    disableBusy.value = false;
  }
}

async function toggleTwoFactor() {
  if (twoFactorExpanded.value) {
    twoFactorExpanded.value = false;
    return;
  }
  if (status.value.enabled || setupSecret.value) {
    twoFactorExpanded.value = true;
    return;
  }
  await startTwoFactorSetup();
}

function formatDateTime(value: string | null): string {
  if (!value) return t("security.apiTokenNeverUsed");
  return formatSystemDateTime(value) || value;
}

function tokenExpiryLabel(value: string | null): string {
  if (!value) return t("security.apiTokenNeverExpires");
  return formatSystemDate(value) || value;
}

function tokenStatusLabel(value: ApiToken["status"]): string {
  if (value === "renewal_required") return t("security.apiTokenRenewalRequired");
  return t(`security.apiToken${value[0].toUpperCase()}${value.slice(1)}`);
}

function tokenStatusTone(value: ApiToken["status"]): StatusTagType {
  if (value === "active") return "success";
  if (value === "expired" || value === "renewal_required") return "warning";
  return "neutral";
}

function disableTokenExpiryDate(date: Date): boolean {
  return systemDateKey(date) <= systemDateKey();
}

async function createToken() {
  const name = tokenName.value.trim();
  if (tokenCreateBusy.value || !name) return;
  tokenCreateBusy.value = true;
  tokenError.value = "";
  try {
    const expiry = tokenNeverExpires.value
      ? { expires_at: null }
      : tokenExpires.value
        ? { expires_at: tokenExpires.value }
        : {};
    const response = await props.request<CreatedApiToken>("/auth/api-tokens/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        ...expiry,
      }),
    });
    oneTimeToken.value = response.token;
    tokenName.value = "";
    tokenExpires.value = null;
    tokenNeverExpires.value = false;
    tokenCreateExpanded.value = false;
    tokenListExpanded.value = true;
    await loadTokens();
    ElMessage.success(t("security.apiTokenCreated"));
  } catch (error) {
    tokenError.value = errorText(error, t("security.apiTokenCreateFailed"));
  } finally {
    tokenCreateBusy.value = false;
  }
}

function cancelTokenCreate() {
  if (tokenCreateBusy.value) return;
  tokenName.value = "";
  tokenExpires.value = null;
  tokenNeverExpires.value = false;
  tokenError.value = "";
  tokenCreateExpanded.value = false;
}

function toggleTokenCreate() {
  if (tokenCreateBusy.value) return;
  if (tokenCreateExpanded.value) {
    cancelTokenCreate();
  } else {
    tokenError.value = "";
    tokenCreateExpanded.value = true;
  }
}

function toggleTokenList() {
  tokenListExpanded.value = !tokenListExpanded.value;
}

async function revokeToken(token: ApiToken) {
  if (token.revoked_at) return;
  try {
    await ElMessageBox.confirm(
      t("security.apiTokenRevokeConfirm", { name: token.name }),
      t("security.apiTokenRevokeTitle"),
      { type: "warning", confirmButtonText: t("security.apiTokenRevoke"), cancelButtonText: t("common.cancel") },
    );
  } catch {
    return;
  }
  try {
    await props.request(`/auth/api-tokens/${token.id}/`, { method: "DELETE" });
    ElMessage.success(t("security.apiTokenRevokedSuccess"));
    await loadTokens();
  } catch (error) {
    tokenError.value = errorText(error, t("security.apiTokenRevokeFailed"));
  }
}

async function copyValue(value: string) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
    } else {
      const input = document.createElement("textarea");
      input.value = value;
      input.style.position = "fixed";
      input.style.opacity = "0";
      document.body.appendChild(input);
      input.focus();
      input.select();
      document.execCommand("copy");
      input.remove();
    }
    ElMessage.success(t("common.copied"));
  } catch {
    ElMessage.error(t("security.apiTokenCopyFailed"));
  }
}

watch(() => props.active, (active) => {
  if (active) {
    void load();
  } else {
    resetSetup(true);
    oneTimeToken.value = "";
    tokenCreateExpanded.value = false;
  }
}, { immediate: true });
</script>

<template>
  <div class="account-security-panel">
    <div v-if="loading && !tokens.length && !status.configured" class="account-security-panel__skeleton" role="status">
      <el-skeleton :rows="4" animated />
    </div>
    <div v-else-if="loadError" class="account-security-panel__state account-security-panel__state--error" role="alert">
      <span>{{ loadError }}</span>
      <el-button type="primary" link @click="load">{{ t('common.retry') }}</el-button>
    </div>
    <template v-else>
      <div class="account-security-settings-list">
        <section v-if="!enrollmentRequired" class="account-security-setting">
          <div class="account-security-setting__lead">
            <span class="account-security-setting__icon" aria-hidden="true"><Lock /></span>
            <div class="account-security-setting__content">
              <h4 class="account-security-setting__title">{{ t('security.loginPasswordTitle') }}</h4>
              <p class="account-security-setting__description">
                {{ authSource === 'ldap' ? t('security.loginPasswordLdapDesc') : t('security.loginPasswordLocalDesc') }}
              </p>
            </div>
          </div>
          <div class="account-security-setting__actions">
            <StatusTag v-if="authSource === 'ldap'" tone="neutral" :label="t('security.ldapManaged')" />
            <el-button v-else text type="primary" @click="emit('change-password')">
              {{ t('auth.changePassword') }}
            </el-button>
          </div>
        </section>

        <section class="account-security-setting">
          <div class="account-security-setting__lead">
            <span
              class="account-security-setting__icon"
              :class="{ 'is-active': status.enabled }"
              aria-hidden="true"
            ><Iphone /></span>
            <div class="account-security-setting__content">
              <h4 class="account-security-setting__title">{{ t('security.twoFactorTitle') }}</h4>
              <p class="account-security-setting__description">{{ t('security.twoFactorDescription') }}</p>
            </div>
          </div>
          <div class="account-security-setting__actions">
            <StatusTag
              :tone="status.enabled ? 'success' : 'neutral'"
              :label="status.enabled ? t('security.twoFactorEnabled') : t('security.twoFactorDisabled')"
            />
            <el-button
              v-if="!status.enabled || !status.enforced"
              text
              type="primary"
              :loading="setupBusy"
              :disabled="disableBusy"
              :aria-expanded="twoFactorExpanded"
              aria-controls="account-security-two-factor-details"
              @click="toggleTwoFactor"
            >
              {{ twoFactorExpanded ? t('security.collapseSecurity') : status.enabled ? t('security.manageTwoFactor') : t('security.setupTwoFactor') }}
            </el-button>
          </div>
        </section>

        <div v-if="twoFactorExpanded" id="account-security-two-factor-details" class="account-security-expanded account-security-expanded--two-factor">
          <template v-if="status.enabled">
            <p class="account-security-help">{{ t('security.twoFactorDisableHelp') }}</p>
            <div class="account-security-inline-form account-security-inline-form--confirm">
              <el-input
                v-model="disablePassword"
                type="password"
                show-password
                autocomplete="current-password"
                :placeholder="t('security.currentPassword')"
                :aria-label="t('security.currentPassword')"
              />
              <el-input
                v-model="disableCode"
                class="account-security-code"
                maxlength="6"
                inputmode="numeric"
                autocomplete="one-time-code"
                :placeholder="t('auth.twoFactorCodePlaceholder')"
                :aria-label="t('auth.twoFactorCode')"
              />
              <el-button :disabled="disableBusy" @click="resetSetup(true)">{{ t('common.cancel') }}</el-button>
              <el-button type="danger" plain :loading="disableBusy" :disabled="!disablePassword || disableCode.trim().length !== 6" @click="disableTwoFactor">
                {{ t('security.disableTwoFactor') }}
              </el-button>
            </div>
          </template>
          <div v-else-if="setupSecret" class="account-security-setup">
            <div class="account-security-setup__qr">
              <img v-if="setupQr" :src="setupQr" :alt="t('security.twoFactorQrAlt')" />
            </div>
            <div class="account-security-setup__copy">
              <strong>{{ t('security.scanTwoFactorQr') }}</strong>
              <p>{{ t('security.manualTwoFactorSecret') }}</p>
              <div class="account-security-secret">
                <code>{{ setupSecret }}</code>
                <el-button text type="primary" :icon="CopyDocument" :aria-label="t('security.copySecret')" @click="copyValue(setupSecret)">
                  {{ t('security.copySecret') }}
                </el-button>
              </div>
              <div class="account-security-inline-form account-security-inline-form--confirm">
                <el-input
                  v-model="setupCode"
                  class="account-security-code"
                  maxlength="6"
                  inputmode="numeric"
                  autocomplete="one-time-code"
                  :placeholder="t('auth.twoFactorCodePlaceholder')"
                  :aria-label="t('auth.twoFactorCode')"
                />
                <el-button :disabled="setupBusy" @click="resetSetup(true)">{{ t('common.cancel') }}</el-button>
                <el-button type="primary" :loading="setupBusy" :disabled="setupCode.trim().length !== 6" @click="confirmTwoFactor">
                  {{ t('security.confirmTwoFactor') }}
                </el-button>
              </div>
            </div>
          </div>
          <p v-else class="account-security-help">{{ t('security.twoFactorDisabledHelp') }}</p>
        </div>

        <section v-if="!enrollmentRequired" class="account-security-setting">
          <div class="account-security-setting__lead">
            <span class="account-security-setting__icon" aria-hidden="true"><Key /></span>
            <div class="account-security-setting__content">
              <h4 class="account-security-setting__title">{{ t('security.apiTokensTitle') }}</h4>
              <p class="account-security-setting__description">
                {{ t('security.apiTokensDescription') }} · {{ t('security.apiTokenCount', { count: tokens.length }) }}
              </p>
            </div>
          </div>
          <div class="account-security-setting__actions">
            <el-button
              v-if="tokens.length"
              text
              type="primary"
              :aria-expanded="tokenListExpanded"
              aria-controls="account-security-token-list"
              @click="toggleTokenList"
            >
              {{ tokenListExpanded ? t('security.collapseSecurity') : t('security.apiTokenManage') }}
            </el-button>
            <el-button
              type="primary"
              plain
              size="small"
              :loading="tokenCreateBusy"
              :aria-expanded="tokenCreateExpanded"
              aria-controls="account-security-token-create"
              @click="toggleTokenCreate"
            >
              {{ tokenCreateExpanded ? t('security.collapseSecurity') : t('security.apiTokenCreate') }}
            </el-button>
          </div>
        </section>

        <el-alert
          v-if="oneTimeToken"
          type="warning"
          show-icon
          closable
          class="account-security-token-alert"
          :title="t('security.apiTokenOneTimeWarning')"
          @close="oneTimeToken = ''"
        >
          <div class="account-security-token-alert__value">
            <code>{{ oneTimeToken }}</code>
            <el-button type="primary" text :icon="CopyDocument" @click="copyValue(oneTimeToken)">{{ t('security.apiTokenCopy') }}</el-button>
          </div>
        </el-alert>

        <div v-if="tokenCreateExpanded" id="account-security-token-create" class="account-security-expanded account-security-expanded--token-create">
          <div class="account-security-token-form">
            <el-input v-model="tokenName" :placeholder="t('security.apiTokenNamePlaceholder')" :aria-label="t('security.apiTokenName')" maxlength="80" />
            <el-date-picker
              v-model="tokenExpires"
              type="date"
              value-format="YYYY-MM-DD"
              :format="systemDatePickerFormat()"
              clearable
              value-on-clear=""
              :disabled="tokenNeverExpires"
              :disabled-date="disableTokenExpiryDate"
              :placeholder="t('security.apiTokenExpires')"
              :aria-label="t('security.apiTokenExpires')"
            />
          </div>
          <div class="account-security-token-expiry-options">
            <el-checkbox v-model="tokenNeverExpires">{{ t('security.apiTokenNeverExpiresOption') }}</el-checkbox>
            <p class="account-security-help">{{ t('security.apiTokenDefaultExpiryHelp') }}</p>
          </div>
          <div v-if="tokenError" class="account-security-panel__inline-error" role="alert">{{ tokenError }}</div>
          <div class="account-security-token-form__actions">
            <el-button :disabled="tokenCreateBusy" @click="cancelTokenCreate">{{ t('common.cancel') }}</el-button>
            <el-button type="primary" :loading="tokenCreateBusy" :disabled="!tokenName.trim()" @click="createToken">{{ t('security.apiTokenCreate') }}</el-button>
          </div>
        </div>

        <div v-if="tokenListExpanded && tokens.length" id="account-security-token-list" class="account-security-expanded account-security-expanded--tokens">
          <div v-if="tokenLoading" class="account-security-panel__muted" role="status">{{ t('security.securityLoading') }}</div>
          <div v-else class="account-security-token-list">
            <div v-for="token in tokens" :key="token.id" class="account-security-token-row">
              <div class="account-security-token-row__main">
                <div class="account-security-token-row__title">
                  <strong>{{ token.name }}</strong>
                  <StatusTag :tone="tokenStatusTone(token.status)" :label="tokenStatusLabel(token.status)" />
                </div>
                <code class="account-security-token-prefix">{{ token.token_prefix }}••••</code>
              </div>
              <div class="account-security-token-row__meta">
                <span>{{ t('security.apiTokenCreatedAt') }} {{ formatDateTime(token.created_at) }}</span>
                <span>{{ t('security.apiTokenExpires') }} {{ tokenExpiryLabel(token.expires_at) }}</span>
                <span>{{ t('security.apiTokenLastUsed') }} {{ formatDateTime(token.last_used_at) }}</span>
              </div>
              <el-button
                v-if="!token.revoked_at"
                text
                type="danger"
                :icon="Delete"
                :aria-label="`${t('security.apiTokenRevoke')}: ${token.name}`"
                @click="revokeToken(token)"
              >{{ t('security.apiTokenRevoke') }}</el-button>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.account-security-panel {
  min-width: 0;
}

.account-security-panel__skeleton {
  padding: 12px 0;
}

.account-security-settings-list {
  display: grid;
  min-width: 0;
}

.account-security-setting {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  min-width: 0;
  padding: 14px 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.account-security-setting:first-child {
  border-top: 0;
  padding-top: 4px;
}

.account-security-setting__lead {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.account-security-setting__icon {
  display: grid;
  flex: 0 0 34px;
  place-items: center;
  width: 34px;
  height: 34px;
  margin-top: 2px;
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 16px;
}

.account-security-setting__icon.is-active {
  background: #eaf8f1;
  color: var(--color-success, var(--el-color-success));
}

.account-security-setting__content {
  min-width: 0;
}

.account-security-setting__title {
  margin: 0;
  color: var(--el-text-color-primary);
  font-size: var(--el-font-size-base);
  font-weight: 600;
  line-height: 22px;
}

.account-security-setting__description,
.account-security-help,
.account-security-setup__copy p {
  margin: 2px 0 0;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 19px;
  overflow-wrap: anywhere;
}

.account-security-setting__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-shrink: 0;
  gap: 8px;
  min-width: 0;
}

.account-security-expanded {
  min-width: 0;
  margin-bottom: 14px;
  padding: 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-md);
  background: var(--el-fill-color-lighter);
}

.account-security-expanded--tokens {
  padding: 6px 14px;
  background: var(--el-bg-color);
}

.account-security-inline-form,
.account-security-secret,
.account-security-token-alert__value {
  display: flex;
  align-items: center;
  gap: 10px;
}

.account-security-inline-form {
  flex-wrap: wrap;
  margin-top: 12px;
}

.account-security-code {
  max-width: 170px;
}

.account-security-setup {
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  align-items: flex-start;
  gap: 18px;
}

.account-security-setup__qr {
  flex: 0 0 168px;
  width: 168px;
  height: 168px;
  padding: 6px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-sm);
  background: #fff;
}

.account-security-setup__qr img {
  display: block;
  width: 100%;
  height: 100%;
}

.account-security-setup__copy {
  min-width: 0;
}

.account-security-secret {
  justify-content: space-between;
  max-width: 380px;
  margin-top: 10px;
  padding: 6px 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-sm);
  background: var(--el-bg-color);
}

.account-security-secret code,
.account-security-token-alert code,
.account-security-token-row code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: var(--font-size-xs);
  overflow-wrap: anywhere;
  word-break: break-word;
}

.account-security-token-alert {
  margin: 0 0 14px;
}

.account-security-token-alert__value {
  justify-content: space-between;
  min-width: 0;
  flex-wrap: wrap;
  margin-top: 6px;
}

.account-security-token-alert__value code {
  min-width: 0;
  flex: 1 1 240px;
}

.account-security-token-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(150px, 180px);
  align-items: center;
  min-width: 0;
  gap: 10px;
}

.account-security-token-form .el-input,
.account-security-token-form .el-date-editor {
  width: 100%;
  min-width: 0;
}

.account-security-token-form__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 12px;
}

.account-security-token-expiry-options {
  margin-top: 8px;
}

.account-security-panel__inline-error {
  margin-top: 8px;
  color: var(--el-color-danger);
  font-size: var(--font-size-xs);
}

.account-security-panel__muted,
.account-security-panel__state {
  color: var(--el-text-color-secondary);
}

.account-security-panel__state {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 100px;
}

.account-security-panel__state--error {
  justify-content: space-between;
  color: var(--el-color-danger);
}

.account-security-token-list {
  display: grid;
}

.account-security-token-row {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--el-border-color-lighter);
}

.account-security-token-row:first-child {
  border-top: 0;
}

.account-security-token-row__main,
.account-security-token-row__meta {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.account-security-token-row__title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.account-security-token-prefix {
  display: inline-block;
  width: fit-content;
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
}

.account-security-token-row__meta {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 1.45;
}

.account-security-token-row > .el-button {
  align-self: center;
  margin: 0;
}

@media (max-width: 680px) {
  .account-security-setting {
    grid-template-columns: 1fr;
    align-items: start;
  }

  .account-security-setting__actions,
  .account-security-token-alert__value {
    justify-content: flex-start;
  }

  .account-security-setup,
  .account-security-token-form {
    display: flex;
    flex-direction: column;
    align-items: stretch;
  }

  .account-security-setup__qr {
    align-self: center;
  }

  .account-security-code,
  .account-security-token-form .el-input,
  .account-security-token-form .el-date-editor {
    width: 100%;
    max-width: none;
  }

  .account-security-token-row {
    grid-template-columns: 1fr;
  }

  .account-security-token-row .el-button {
    justify-self: start;
  }
}
</style>
