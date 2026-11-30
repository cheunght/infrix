<script setup lang="ts">
import { computed, ref, type Ref } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { useI18n } from "vue-i18n";
import AccountSecurityPanel from "../AccountSecurityPanel.vue";
import ActionDialogShell from "../ActionDialogShell.vue";
import FieldHelp from "../FieldHelp.vue";
import FormDialogShell from "../FormDialogShell.vue";
import { roleLabel } from "../../business-enums";
import type { Locale } from "../../i18n";
import type { RequestFn } from "../../page-context";
import { formatSystemDateTime, systemSettingsState } from "../../system-settings";

export interface OverlayAuthContext {
  username: Ref<string>;
  loadProfile: () => void | Promise<boolean>;
  showPasswordModal: Ref<boolean>;
  passwordChangeRequired: Ref<boolean>;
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
  roleCode: Readonly<Ref<string>>;
  roleName: Readonly<Ref<string>>;
  userIsActive: Ref<boolean>;
  lastLogin: Ref<string | null>;
  saveProfile: () => void | Promise<boolean>;
  changePassword: () => void | Promise<void>;
}

const props = defineProps<{
  request: RequestFn;
  auth: OverlayAuthContext;
}>();

const { t } = useI18n();

const {
  username,
  loadProfile,
  showPasswordModal,
  passwordChangeRequired,
  passwordForm,
  passwordSaving,
  passwordError,
  passwordFormErrors,
  changePassword,
  showProfileModal,
  profileForm,
  profileLoading,
  profileSaving,
  profileError,
  profileFormErrors,
  roleCode,
  roleName,
  userIsActive,
  lastLogin,
  saveProfile,
} = props.auth;

const localizedRoleName = computed(() => roleLabel(roleCode.value, roleName.value || roleCode.value));
const passwordChangeHelp = computed(() =>
  passwordChangeRequired.value
    ? `${t("auth.passwordHint", { min: systemSettingsState.passwordMinLength })} ${t("auth.firstLoginHint")}`
    : t("auth.passwordHint", { min: systemSettingsState.passwordMinLength }),
);

const passwordFormRef = ref<FormInstance>();
const profileFormRef = ref<FormInstance>();

const passwordFormRules = computed<FormRules>(() => ({
  old_password: [{ required: true, message: t("overlay.enterOldPassword"), trigger: "blur" }],
  new_password: [
    { required: true, message: t("overlay.enterNewPassword"), trigger: "blur" },
    {
      validator: (_rule, value, callback) => {
        const password = String(value || "");
        if (password && password.length < systemSettingsState.passwordMinLength) {
          callback(new Error(t("validation.passwordMin", { min: systemSettingsState.passwordMinLength })));
        } else {
          callback();
        }
      },
      trigger: ["blur", "change"],
    },
  ],
  confirm_password: [
    { required: true, message: t("overlay.confirmNewPassword"), trigger: "blur" },
    {
      validator: (_rule, value, callback) => {
        if (String(value || "") !== String(passwordForm.value.new_password || "")) {
          callback(new Error(t("validation.newPasswordMismatch")));
        } else {
          callback();
        }
      },
      trigger: ["blur", "change"],
    },
  ],
}));

const profileFormRules = computed<FormRules>(() => ({
  first_name: [{ max: 150, message: t("overlay.firstNameMax"), trigger: ["blur", "change"] }],
  last_name: [{ max: 150, message: t("overlay.lastNameMax"), trigger: ["blur", "change"] }],
  email: [{ type: "email", message: t("validation.invalidEmail"), trigger: ["blur", "change"] }],
}));

function formatProfileDateTime(value: string | null) {
  if (!value) return t("overlay.noRecords");
  return formatSystemDateTime(value) || value;
}

async function submitPassword() {
  const valid = await passwordFormRef.value?.validate().catch(() => false);
  if (valid !== true) return;
  await changePassword();
}

async function submitProfile() {
  const valid = await profileFormRef.value?.validate().catch(() => false);
  if (valid !== true) return;
  await saveProfile();
}
</script>

<template>
  <FormDialogShell
    v-model="showProfileModal"
    :title="t('auth.profileTitle')"
    size="large"
    class="profile-settings-dialog"
    :loading="profileLoading"
    :show-close="!profileSaving"
    :close-on-click-modal="!profileSaving"
    :close-on-press-escape="!profileSaving"
    :close-disabled="profileSaving"
  >
    <div v-if="profileError" class="settings-state settings-state--error profile-state profile-settings-state" role="alert">
      <div class="settings-state__copy"><strong>{{ t('auth.profileLoadFailed') }}</strong><span>{{ profileError }}</span></div>
      <el-button type="primary" plain :loading="profileLoading" @click="loadProfile">{{ t('auth.retryProfile') }}</el-button>
    </div>
    <template v-else>
      <div class="profile-settings-content">
        <section class="profile-settings-summary" :aria-label="t('auth.accountInfo')">
          <div class="profile-settings-summary__identity">
            <strong>{{ username }}</strong>
            <span aria-hidden="true">·</span>
            <span>{{ localizedRoleName || t('common.notAvailable') }}</span>
            <el-tag :type="userIsActive ? 'success' : 'info'" effect="light">
              {{ userIsActive ? t('status.active') : t('status.inactive') }}
            </el-tag>
          </div>
          <span class="profile-settings-summary__last-login">
            {{ t('auth.lastLogin') }}：{{ formatProfileDateTime(lastLogin) }}
          </span>
        </section>

        <el-form
          ref="profileFormRef"
          class="profile-settings-form"
          :model="profileForm"
          :rules="profileFormRules"
          label-position="top"
          :validate-on-rule-change="false"
          @submit.prevent="submitProfile"
        >
          <section class="form-dialog__section profile-settings-section">
            <h3 class="form-dialog__section-title">{{ t('auth.personalInfo') }}</h3>
            <div class="profile-settings-form-grid">
              <el-form-item :label="t('auth.lastName')" prop="last_name" :error="profileFormErrors.last_name">
                <el-input v-model="profileForm.last_name" autocomplete="family-name" maxlength="150" />
              </el-form-item>
              <el-form-item :label="t('auth.firstName')" prop="first_name" :error="profileFormErrors.first_name">
                <el-input v-model="profileForm.first_name" autocomplete="given-name" maxlength="150" />
              </el-form-item>
              <el-form-item :label="t('auth.email')" prop="email" :error="profileFormErrors.email">
                <el-input v-model="profileForm.email" type="email" autocomplete="email" maxlength="254" />
              </el-form-item>
              <el-form-item :label="t('auth.language')" prop="locale">
                <el-select v-model="profileForm.locale" :aria-label="t('auth.languagePreference')">
                  <el-option value="zh-CN" :label="t('auth.simplifiedChinese')" />
                  <el-option value="en-US" :label="t('auth.english')" />
                </el-select>
              </el-form-item>
            </div>
          </section>
        </el-form>
        <section class="profile-settings-security">
          <div class="profile-settings-section-heading">
            <h3 class="profile-settings-section-heading__title">{{ t('security.accountSecurity') }}</h3>
          </div>
          <AccountSecurityPanel :request="request" :active="showProfileModal" />
        </section>
      </div>
    </template>
    <template #footer>
      <el-button :disabled="profileSaving" @click="showProfileModal = false">{{ t('common.cancel') }}</el-button>
      <el-button v-if="!profileError" type="primary" :loading="profileSaving" :disabled="profileSaving" @click="submitProfile">{{ t('common.save') }}</el-button>
    </template>
  </FormDialogShell>

  <ActionDialogShell
    v-model="showPasswordModal"
    :title="passwordChangeRequired ? t('auth.forcePasswordChangeTitle') : t('auth.changePassword')"
    size="small"
    :pending="passwordSaving"
    :error="passwordError"
    :show-close="!passwordChangeRequired && !passwordSaving"
    :close-on-click-modal="!passwordChangeRequired && !passwordSaving"
    :close-on-press-escape="!passwordChangeRequired && !passwordSaving"
    :close-disabled="passwordSaving"
  >
    <el-form ref="passwordFormRef" :model="passwordForm" :rules="passwordFormRules" label-position="top" :validate-on-rule-change="false" @submit.prevent="submitPassword">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('overlay.passwordInformation') }}</h3>
        <el-form-item :label="t('auth.oldPassword')" prop="old_password" required :error="passwordFormErrors.old_password"><el-input v-model="passwordForm.old_password" type="password" show-password autocomplete="current-password" /></el-form-item>
        <el-form-item :label="t('auth.newPassword')" prop="new_password" required :error="passwordFormErrors.new_password">
          <el-input v-model="passwordForm.new_password" type="password" show-password autocomplete="new-password" />
          <FieldHelp :text="passwordChangeHelp" />
        </el-form-item>
        <el-form-item :label="t('overlay.confirmNewPassword')" prop="confirm_password" required :error="passwordFormErrors.confirm_password"><el-input v-model="passwordForm.confirm_password" type="password" show-password autocomplete="new-password" /></el-form-item>
      </section>
    </el-form>
    <template #footer>
      <el-button v-if="!passwordChangeRequired" :disabled="passwordSaving" @click="showPasswordModal = false">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="passwordSaving" :disabled="passwordSaving" @click="submitPassword">{{ t('common.save') }}</el-button>
    </template>
  </ActionDialogShell>
</template>
