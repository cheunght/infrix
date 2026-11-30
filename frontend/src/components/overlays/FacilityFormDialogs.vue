<script setup lang="ts">
import { computed, ref } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { useI18n } from "vue-i18n";
import FormDialogShell from "../FormDialogShell.vue";
import SearchableSelect, { type SearchableSelectOption } from "../SearchableSelect.vue";
import type { useFacilities } from "../../composables/useFacilities";
import type { RequestFn } from "../../page-context";
import type { DataCenter } from "../../types";

type FacilitiesState = ReturnType<typeof useFacilities>;

const props = defineProps<{
  request: RequestFn;
  facilities: FacilitiesState;
}>();

const { t } = useI18n();

const {
  showDataCenterModal,
  editingDataCenter,
  dataCenterForm,
  dataCenterSaving,
  dataCenterFormErrors,
  saveDataCenter,
  showRoomModal,
  editingRoom,
  roomForm,
  roomSaving,
  roomFormErrors,
  dataCenters,
  saveRoom,
} = props.facilities;

function mapDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: String(center.id), label: center.name, secondary: center.address || "", data: center };
}

const selectedDataCenterOption = computed<SearchableSelectOption | null>(() => {
  const center = dataCenters.value.find((item) => String(item.id) === roomForm.value.data_center);
  return center ? mapDataCenter(center as unknown as Record<string, unknown>) : null;
});

const dataCenterFormRef = ref<FormInstance>();
const roomFormRef = ref<FormInstance>();

const dataCenterFormRules = computed<FormRules>(() => ({
  name: [
    { required: true, whitespace: true, message: t("overlay.enterDataCenterName"), trigger: "blur" },
    { max: 120, message: t("overlay.dataCenterNameMax"), trigger: "blur" },
  ],
  address: [{ max: 255, message: t("overlay.addressMax"), trigger: "blur" }],
}));

const roomFormRules = computed<FormRules>(() => ({
  data_center: [{ required: true, message: t("overlay.selectDataCenter"), trigger: "change" }],
  name: [
    { required: true, whitespace: true, message: t("overlay.enterRoomName"), trigger: "blur" },
    { max: 120, message: t("overlay.roomNameMax"), trigger: "blur" },
  ],
  owner_name: [{ max: 120, message: t("overlay.ownerMax"), trigger: "blur" }],
  contact_phone: [{ max: 50, message: t("overlay.contactMax"), trigger: "blur" }],
}));

async function submitDataCenter() {
  const valid = await dataCenterFormRef.value?.validate().catch(() => false);
  if (valid !== true) return;
  await saveDataCenter();
}

async function submitRoom() {
  const valid = await roomFormRef.value?.validate().catch(() => false);
  if (valid !== true) return;
  await saveRoom();
}
</script>

<template>
  <FormDialogShell
    v-model="showDataCenterModal"
    :title="editingDataCenter ? t('overlay.editDataCenter') : t('location.createDataCenter')"
    size="medium"
    :saving="dataCenterSaving"
    :show-close="!dataCenterSaving"
    :close-on-click-modal="!dataCenterSaving"
    :close-on-press-escape="!dataCenterSaving"
    :close-disabled="dataCenterSaving"
  >
    <el-form ref="dataCenterFormRef" class="horizontal-form" :model="dataCenterForm" :rules="dataCenterFormRules" label-position="right" :validate-on-rule-change="false" @submit.prevent="submitDataCenter">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('overlay.basicInformation') }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="t('overlay.dataCenterName')" prop="name" required :error="dataCenterFormErrors.name"><el-input v-model="dataCenterForm.name" maxlength="120" /></el-form-item>
          <el-form-item :label="t('common.address')" prop="address" :error="dataCenterFormErrors.address"><el-input v-model="dataCenterForm.address" maxlength="255" /></el-form-item>
          <el-form-item :label="t('common.status')">
            <el-select v-model="dataCenterForm.is_active" :aria-label="t('common.status')">
              <el-option :label="t('status.active')" :value="true" />
              <el-option :label="t('status.inactive')" :value="false" />
            </el-select>
          </el-form-item>
        </div>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="dataCenterSaving" @click="showDataCenterModal = false">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="dataCenterSaving" :disabled="dataCenterSaving" @click="submitDataCenter">{{ editingDataCenter ? t('common.save') : t('common.create') }}</el-button>
    </template>
  </FormDialogShell>

  <FormDialogShell
    v-model="showRoomModal"
    :title="editingRoom ? t('overlay.editRoom') : t('location.createRoom')"
    size="medium"
    :saving="roomSaving"
    :show-close="!roomSaving"
    :close-on-click-modal="!roomSaving"
    :close-on-press-escape="!roomSaving"
    :close-disabled="roomSaving"
  >
    <el-form ref="roomFormRef" class="horizontal-form" :model="roomForm" :rules="roomFormRules" label-position="right" :validate-on-rule-change="false" @submit.prevent="submitRoom">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('overlay.basicInformation') }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="t('common.dataCenter')" prop="data_center" required :error="roomFormErrors.data_center">
            <SearchableSelect
              v-model="roomForm.data_center"
              :request="request"
              endpoint="/data-centers/"
              :map-option="mapDataCenter"
              :placeholder="t('overlay.selectDataCenter')"
              :selected-option="selectedDataCenterOption"
              :base-query="{ is_active: true }"
            />
          </el-form-item>
          <el-form-item :label="t('overlay.roomName')" prop="name" required :error="roomFormErrors.name"><el-input v-model="roomForm.name" maxlength="120" /></el-form-item>
          <el-form-item :label="t('rack.owner')" prop="owner_name" :error="roomFormErrors.owner_name"><el-input v-model="roomForm.owner_name" maxlength="120" /></el-form-item>
          <el-form-item :label="t('overlay.contactPhone')" prop="contact_phone" :error="roomFormErrors.contact_phone"><el-input v-model="roomForm.contact_phone" maxlength="50" /></el-form-item>
          <el-form-item :label="t('common.notes')" :error="roomFormErrors.notes"><el-input v-model="roomForm.notes" type="textarea" :rows="3" /></el-form-item>
          <el-form-item :label="t('common.status')">
            <el-select v-model="roomForm.is_active" :aria-label="t('common.status')">
              <el-option :label="t('status.active')" :value="true" />
              <el-option :label="t('status.inactive')" :value="false" />
            </el-select>
          </el-form-item>
        </div>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="roomSaving" @click="showRoomModal = false">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="roomSaving" :disabled="roomSaving" @click="submitRoom">{{ editingRoom ? t('common.save') : t('common.create') }}</el-button>
    </template>
  </FormDialogShell>
</template>
