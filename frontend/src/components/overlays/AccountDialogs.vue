<script setup lang="ts">
import { computed, ref, useId, watch, type Ref } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { CircleCheck, CircleClose } from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import AccountSecurityPanel from "../AccountSecurityPanel.vue";
import ActionDialogShell from "../ActionDialogShell.vue";
import FieldHelp from "../FieldHelp.vue";
import FormDialogShell from "../FormDialogShell.vue";
import PageTabs, { pageTabPanelAttrs, type PageTabItem } from "../page/PageTabs.vue";
import StatusTag from "../StatusTag.vue";
import { roleLabel } from "../../business-enums";
import type { Locale } from "../../i18n";
import type { RequestFn } from "../../page-context";
import { formatSystemDateTime, systemSettingsState } from "../../system-settings";
import { validateFormAndScroll } from "../../form-validation";
import { useUnsavedDialogGuard } from "../../composables/useUnsavedDialogGuard";

export interface OverlayAuthContext {
  username: Ref<string>;
  userName?: Readonly<Ref<string>>;
  userInitials?: Readonly<Ref<string>>;
  authSource?: Ref<"local" | "ldap">;
  loadProfile: () => void | Promise<boolean>;
  openPasswordModal?: () => void;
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
  userName,
  userInitials,
  authSource,
  loadProfile,
  openPasswordModal,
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

const activeProfileTab = ref<"profile" | "security">("profile");
const profileTabPanelId = useId();
const profileTabs = computed<PageTabItem[]>(() => [
  { label: t("auth.personalInfo"), value: "profile" },
  { label: t("security.accountSecurity"), value: "security" },
]);

watch(showProfileModal, (open) => {
  if (!open) {
    activeProfileTab.value = "profile";
  }
});

const displayAccountName = computed(() => userName?.value || username.value || t("common.currentUser"));
const displayInitials = computed(() => {
  if (userInitials?.value) return userInitials.value;
  return (displayAccountName.value || "U").slice(0, 2).toUpperCase();
});
const currentAuthSource = computed<"local" | "ldap">(() => authSource?.value || "local");
const localizedRoleName = computed(() => roleLabel(roleCode.value, roleName.value || roleCode.value));
const passwordChangeHelp = computed(() =>
  passwordChangeRequired.value
    ? `${t("auth.passwordHint", { min: systemSettingsState.passwordMinLength })} ${t("auth.firstLoginHint")}`
    : t("auth.passwordHint", { min: systemSettingsState.passwordMinLength }),
);

const newPasswordLengthOk = computed(
  () => String(passwordForm.value.new_password || "").length >= systemSettingsState.passwordMinLength,
);
const newPasswordMatchOk = computed(
  () =>
    String(passwordForm.value.new_password || "").length > 0 &&
    String(passwordForm.value.confirm_password || "") === String(passwordForm.value.new_password || ""),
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

function handleOpenPasswordFromSecurity() {
  showProfileModal.value = false;
  if (openPasswordModal) {
    openPasswordModal();
  } else {
    showPasswordModal.value = true;
  }
}

const profileDialogGuard = useUnsavedDialogGuard({
  visible: computed({
    get: () => showProfileModal.value && !profileError.value,
    set: (value) => {
      showProfileModal.value = value;
    },
  }),
  saving: profileSaving,
  loading: profileLoading,
  snapshot: () => JSON.stringify(profileForm.value),
});

const passwordDialogGuard = useUnsavedDialogGuard({
  visible: computed({
    get: () => showPasswordModal.value && !passwordChangeRequired.value,
    set: (value) => {
      showPasswordModal.value = value;
    },
  }),
  saving: computed(() => passwordSaving.value || passwordChangeRequired.value),
  snapshot: () => JSON.stringify(passwordForm.value),
});

async function submitPassword() {
  if (!(await validateFormAndScroll(passwordFormRef.value))) return;
  await changePassword();
}

async function submitProfile() {
  if (!(await validateFormAndScroll(profileFormRef.value))) return;
  const saved = await saveProfile();
  if (saved) profileDialogGuard.resetBaseline();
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
    :close-on-click-modal="false"
    :close-on-press-escape="!profileSaving"
    :close-disabled="profileSaving"
    :confirm-close="profileDialogGuard.confirmClose"
  >
    <div v-if="profileError" class="settings-state settings-state--error profile-state profile-settings-state" role="alert">
      <div class="settings-state__copy"><strong>{{ t('auth.profileLoadFailed') }}</strong><span>{{ profileError }}</span></div>
      <el-button type="primary" plain :loading="profileLoading" @click="loadProfile">{{ t('auth.retryProfile') }}</el-button>
    </div>
    <template v-else>
      <div class="profile-settings-content">
        <section class="profile-identity-card" :aria-label="t('auth.accountInfo')">
          <div class="profile-identity-card__left">
            <span class="profile-identity-card__avatar" aria-hidden="true">{{ displayInitials }}</span>
            <div class="profile-identity-card__meta">
              <div class="profile-identity-card__name-row">
                <strong>{{ displayAccountName }}</strong>
                <StatusTag
                  :tone="userIsActive ? 'success' : 'neutral'"
                  :label="userIsActive ? t('status.active') : t('status.inactive')"
                />
                <el-tag size="small" effect="plain" type="info">
                  {{ currentAuthSource === 'ldap' ? 'LDAP' : t('auth.localAccount') }}
                </el-tag>
              </div>
              <div class="profile-identity-card__sub">
                <span>@{{ username }}</span>
                <span aria-hidden="true">·</span>
                <span>{{ localizedRoleName || t('common.notAvailable') }}</span>
              </div>
            </div>
          </div>
          <div class="profile-identity-card__login">
            <span>{{ t('auth.lastLogin') }}</span>
            <strong>{{ formatProfileDateTime(lastLogin) }}</strong>
          </div>
        </section>

        <PageTabs
          v-model="activeProfileTab"
          :items="profileTabs"
          :panel-id="profileTabPanelId"
        />

        <div v-bind="pageTabPanelAttrs(profileTabPanelId, activeProfileTab)" class="profile-settings-panel">
          <el-form
            v-if="activeProfileTab === 'profile'"
            ref="profileFormRef"
            class="profile-settings-form"
            :model="profileForm"
            :rules="profileFormRules"
            label-position="top"
            :validate-on-rule-change="false"
            @submit.prevent="submitProfile"
          >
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
          </el-form>

          <div v-else class="profile-settings-security">
            <p class="profile-settings-security__hint">{{ t('security.securityInstantHint') }}</p>
            <AccountSecurityPanel
              :request="request"
              :active="showProfileModal && activeProfileTab === 'security'"
              :auth-source="currentAuthSource"
              @change-password="handleOpenPasswordFromSecurity"
            />
          </div>
        </div>
      </div>
    </template>
    <template #footer>
      <template v-if="activeProfileTab === 'profile'">
        <el-button :disabled="profileSaving" @click="profileDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
        <el-button v-if="!profileError" type="primary" :loading="profileSaving" :disabled="profileSaving" @click="submitProfile">{{ t('common.save') }}</el-button>
      </template>
      <el-button v-else @click="profileDialogGuard.requestClose()">{{ t('common.close') }}</el-button>
    </template>
  </FormDialogShell>

  <ActionDialogShell
    v-model="showPasswordModal"
    :title="passwordChangeRequired ? t('auth.forcePasswordChangeTitle') : t('auth.changePassword')"
    size="small"
    :pending="passwordSaving"
    :error="passwordError"
    :show-close="!passwordChangeRequired && !passwordSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!passwordChangeRequired && !passwordSaving"
    :close-disabled="passwordSaving"
    :confirm-close="passwordDialogGuard.confirmClose"
  >
    <el-form ref="passwordFormRef" :model="passwordForm" :rules="passwordFormRules" label-position="top" :validate-on-rule-change="false" @submit.prevent="submitPassword">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('overlay.passwordInformation') }}</h3>
        <el-form-item :label="t('auth.oldPassword')" prop="old_password" required :error="passwordFormErrors.old_password">
          <el-input v-model="passwordForm.old_password" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item :label="t('auth.newPassword')" prop="new_password" required :error="passwordFormErrors.new_password">
          <el-input v-model="passwordForm.new_password" type="password" show-password autocomplete="new-password" />
          <FieldHelp :text="passwordChangeHelp" />
        </el-form-item>
        <el-form-item :label="t('overlay.confirmNewPassword')" prop="confirm_password" required :error="passwordFormErrors.confirm_password">
          <el-input v-model="passwordForm.confirm_password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <ul class="password-rules-checklist" aria-live="polite">
          <li :class="{ 'is-met': newPasswordLengthOk }">
            <el-icon aria-hidden="true">
              <CircleCheck v-if="newPasswordLengthOk" />
              <CircleClose v-else />
            </el-icon>
            <span>{{ t('auth.passwordRuleLength', { min: systemSettingsState.passwordMinLength }) }}</span>
          </li>
          <li :class="{ 'is-met': newPasswordMatchOk }">
            <el-icon aria-hidden="true">
              <CircleCheck v-if="newPasswordMatchOk" />
              <CircleClose v-else />
            </el-icon>
            <span>{{ t('auth.passwordRuleMatch') }}</span>
          </li>
        </ul>
      </section>
    </el-form>
    <template #footer>
      <el-button v-if="!passwordChangeRequired" :disabled="passwordSaving" @click="passwordDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="passwordSaving" :disabled="passwordSaving" @click="submitPassword">{{ t('common.save') }}</el-button>
    </template>
  </ActionDialogShell>
</template>
