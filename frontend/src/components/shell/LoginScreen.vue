<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from "vue";
import { Lock, User, WarningFilled } from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import LanguageSwitcher from "../LanguageSwitcher.vue";

const props = defineProps<{
  brandingLogo: string;
  isCustomLogo?: boolean;
  brandingDisplayName: string;
  username: string;
  password: string;
  loggingIn: boolean;
  loginError: string;
  twoFactorRequired: boolean;
  twoFactorCode: string;
  twoFactorVerifying: boolean;
  twoFactorError: string;
}>();

const emit = defineEmits<{
  "update:username": [value: string];
  "update:password": [value: string];
  "update:twoFactorCode": [value: string];
  login: [];
  "verify-two-factor": [];
  "cancel-two-factor": [];
  "logo-error": [];
}>();

const { t } = useI18n();
const usernameInputRef = ref<{ focus?: () => void } | null>(null);
const twoFactorInputRef = ref<{ focus?: () => void } | null>(null);
const capsLockActive = ref(false);

function handlePasswordKeyState(event: KeyboardEvent) {
  if (typeof event.getModifierState === "function") {
    capsLockActive.value = event.getModifierState("CapsLock");
  }
}

function handleTwoFactorInput(value: string) {
  emit("update:twoFactorCode", value.replace(/\D/g, "").slice(0, 6));
}

onMounted(() => {
  void nextTick(() => {
    if (props.twoFactorRequired) twoFactorInputRef.value?.focus?.();
    else usernameInputRef.value?.focus?.();
  });
});

watch(
  () => props.twoFactorRequired,
  (required) => {
    capsLockActive.value = false;
    void nextTick(() => {
      if (required) twoFactorInputRef.value?.focus?.();
      else usernameInputRef.value?.focus?.();
    });
  },
);
</script>

<template>
  <div class="login-screen">
    <div class="login-card">
      <div class="login-language-switcher">
        <LanguageSwitcher :disabled="loggingIn || twoFactorVerifying" />
      </div>
      <div class="login-brand">
        <img
          class="login-brand-wordmark"
          :class="{ 'is-custom-logo': isCustomLogo }"
          :src="brandingLogo"
          :alt="brandingDisplayName"
          @error="emit('logo-error')"
        />
        <div class="login-brand-subtitle">{{ t('auth.productSubtitle') }}</div>
      </div>
      <template v-if="twoFactorRequired">
        <div class="two-factor-login-copy">
          <strong>{{ t('auth.twoFactorRequiredTitle') }}</strong>
          <span>{{ t('auth.twoFactorRequiredDescription') }}</span>
        </div>
        <el-form label-position="top" @submit.prevent="emit('verify-two-factor')">
          <el-form-item :label="t('auth.twoFactorCode')" required>
            <el-input
              ref="twoFactorInputRef"
              :model-value="twoFactorCode"
              class="login-totp-input"
              size="large"
              maxlength="6"
              inputmode="numeric"
              autocomplete="one-time-code"
              :placeholder="t('auth.twoFactorCodePlaceholder')"
              @update:model-value="handleTwoFactorInput"
            />
          </el-form-item>
          <div v-if="twoFactorError" class="login-error login-error--banner" role="alert">
            <el-icon aria-hidden="true"><WarningFilled /></el-icon>
            <span>{{ twoFactorError }}</span>
          </div>
          <el-button
            class="login-button"
            type="primary"
            size="large"
            native-type="submit"
            block
            :loading="twoFactorVerifying"
            :disabled="twoFactorVerifying || twoFactorCode.trim().length !== 6"
          >{{ t('auth.verifyTwoFactor') }}</el-button>
          <el-button
            class="two-factor-back-button"
            text
            :disabled="twoFactorVerifying"
            @click="emit('cancel-two-factor')"
          >
            {{ t('auth.backToLogin') }}
          </el-button>
        </el-form>
      </template>
      <template v-else>
        <el-form label-position="top" @submit.prevent="emit('login')">
          <el-form-item :label="t('auth.username')" required>
            <el-input
              ref="usernameInputRef"
              :model-value="username"
              size="large"
              :prefix-icon="User"
              autocomplete="username"
              :placeholder="t('auth.usernamePlaceholder')"
              @update:model-value="emit('update:username', $event)"
            />
          </el-form-item>
          <el-form-item :label="t('auth.password')" required>
            <el-input
              :model-value="password"
              size="large"
              :prefix-icon="Lock"
              type="password"
              show-password
              autocomplete="current-password"
              :placeholder="t('auth.passwordPlaceholder')"
              @update:model-value="emit('update:password', $event)"
              @keydown="handlePasswordKeyState"
              @keyup="handlePasswordKeyState"
              @blur="capsLockActive = false"
            />
            <div v-if="capsLockActive" class="login-capslock-hint" role="status">
              <el-icon aria-hidden="true"><WarningFilled /></el-icon>
              <span>{{ t('auth.capsLockOn') }}</span>
            </div>
          </el-form-item>
          <div v-if="loginError" class="login-error login-error--banner" role="alert">
            <el-icon aria-hidden="true"><WarningFilled /></el-icon>
            <span>{{ loginError }}</span>
          </div>
          <el-button
            class="login-button"
            type="primary"
            size="large"
            native-type="submit"
            block
            :loading="loggingIn"
            :disabled="loggingIn || !username.trim() || !password"
          >{{ t('auth.login') }}</el-button>
        </el-form>
      </template>
    </div>
  </div>
</template>

<style scoped>
.login-error--banner {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 9px 12px;
  border-radius: var(--radius-md);
  background: var(--el-color-danger-light-9);
  border: 1px solid var(--el-color-danger-light-7);
  color: var(--el-color-danger);
  font-size: 13px;
  line-height: 1.45;
}

.login-error--banner .el-icon {
  margin-top: 2px;
  flex-shrink: 0;
}

.login-capslock-hint {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-top: 6px;
  font-size: 12px;
  color: var(--el-color-warning-dark-2);
  line-height: 1.3;
}

.login-totp-input :deep(.el-input__inner) {
  letter-spacing: 0.25em;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}
</style>
