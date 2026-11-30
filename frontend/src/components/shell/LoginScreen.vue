<script setup lang="ts">
import { Lock, User } from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import LanguageSwitcher from "../LanguageSwitcher.vue";

defineProps<{
  brandingLogo: string;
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
              :model-value="twoFactorCode"
              size="large"
              maxlength="6"
              inputmode="numeric"
              autocomplete="one-time-code"
              :placeholder="t('auth.twoFactorCodePlaceholder')"
              @update:model-value="emit('update:twoFactorCode', $event)"
            />
          </el-form-item>
          <div v-if="twoFactorError" class="login-error">{{ twoFactorError }}</div>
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
              :model-value="username"
              size="large"
              :prefix-icon="User"
              autocomplete="username"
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
              @update:model-value="emit('update:password', $event)"
            />
          </el-form-item>
          <div v-if="loginError" class="login-error">{{ loginError }}</div>
          <el-button
            class="login-button"
            type="primary"
            size="large"
            native-type="submit"
            block
            :loading="loggingIn"
            :disabled="loggingIn"
          >{{ t('auth.login') }}</el-button>
        </el-form>
      </template>
    </div>
  </div>
</template>
