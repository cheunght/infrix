<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import type { Rack } from "../types";
import { statusLabel, statusTone } from "../status";
import StatusTag from "./StatusTag.vue";
import RackHint from "./RackHint.vue";

const props = defineProps<{
  rack: Rack;
  canViewAssets?: boolean;
  selectedAssetId?: number | null;
}>();
const emit = defineEmits<{ "select-asset": [id: number] }>();
const { t } = useI18n();
const devices = computed(() => [...props.rack.allocations].sort((a, b) => b.end_u - a.end_u));
const unavailable = () => t("common.notAvailable");
const deviceFilter = ref("");
watch(() => props.rack.id, () => {
  deviceFilter.value = "";
});
const filteredDevices = computed(() => {
  const keyword = deviceFilter.value.trim().toLowerCase();
  if (!keyword) return devices.value;
  return devices.value.filter((device) => {
    const uText = `u${device.start_u}-u${device.end_u}`;
    return (
      (device.asset_name || "").toLowerCase().includes(keyword) ||
      (device.asset_no || "").toLowerCase().includes(keyword) ||
      (device.device_type_name || "").toLowerCase().includes(keyword) ||
      uText.includes(keyword)
    );
  });
});
</script>

<template>
  <section class="rack-overview">
    <el-card v-if="canViewAssets" class="rack-overview-card rack-installed-card" shadow="never">
      <template #header>
        <div class="rack-overview-heading">
          <strong>{{ t(rack.occupancy_restricted ? 'rack.visibleDevices' : 'rack.installedDevices') }} ({{ devices.length }})</strong>
          <el-input
            v-if="devices.length >= 6"
            v-model="deviceFilter"
            class="rack-installed-filter"
            size="small"
            clearable
            :placeholder="t('rack.filterInstalledPlaceholder')"
            :aria-label="t('rack.filterInstalledPlaceholder')"
          />
        </div>
      </template>
      <div v-if="filteredDevices.length" class="rack-installed-scroll" tabindex="0" :aria-label="t('rack.installedDevices')">
        <table class="rack-installed-table">
          <thead>
            <tr>
              <th>{{ t('rack.uPosition') }}</th>
              <th>{{ t('common.name') }}</th>
              <th>{{ t('common.type') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="device in filteredDevices" :key="device.asset" :class="{ 'is-selected': selectedAssetId === device.asset }">
              <td class="rack-installed-table__u">U{{ device.start_u }}–U{{ device.end_u }}</td>
              <td>
                <div class="rack-installed-table__name">
                  <span
                    class="rack-installed-table__dot"
                    :style="{ backgroundColor: device.device_type_color || '#64748b' }"
                    aria-hidden="true"
                  />
                  <RackHint
                    :heading="device.asset_name || device.asset_no"
                    :subtitle="device.asset_no"
                    :fields="[
                      { label: t('common.type'), value: device.device_type_name || unavailable() },
                      { label: t('rack.uPosition'), value: `U${device.start_u}–U${device.end_u} · ${device.units}U` },
                      { label: t('common.status'), value: statusLabel(device.status) },
                    ]"
                  >
                    <el-button link type="primary" @click="emit('select-asset', device.asset)">
                      {{ device.asset_name || device.asset_no }}
                    </el-button>
                  </RackHint>
                  <StatusTag
                    v-if="device.status === 'repair' || device.status === 'retired'"
                    size="small"
                    :tone="statusTone(device.status)"
                    :label="statusLabel(device.status)"
                  />
                </div>
              </td>
              <td>{{ device.device_type_name || unavailable() }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <el-empty
        v-else
        :image-size="40"
        :description="deviceFilter.trim() ? t('common.noMatching', { resource: t(rack.occupancy_restricted ? 'rack.visibleDevices' : 'rack.installedDevices') }) : t(rack.occupancy_restricted ? 'rack.noVisibleDevices' : 'rack.noInstalledDevices')"
      />
    </el-card>
  </section>
</template>
