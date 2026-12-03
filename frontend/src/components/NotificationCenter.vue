<script setup lang="ts">
import { computed, onMounted, ref, watch, type Component } from "vue";
import { useI18n } from "vue-i18n";
import {
  Bell,
  Box,
  Check,
  DocumentChecked,
  Key,
  Refresh,
  Timer,
  Warning,
} from "@element-plus/icons-vue";
import { formatSystemDate, formatSystemDateTime } from "../system-settings";
import { useNotifications } from "../composables/useNotifications";
import type { OperationalAlert, OperationalAlertLevel } from "../types";
import type { CapabilityFn, RequestFn } from "../page-context";

const props = defineProps<{
  request: RequestFn;
  can: CapabilityFn;
  username: string;
}>();

const emit = defineEmits<{
  select: [alert: OperationalAlert];
}>();

const { t } = useI18n();
const visible = ref(false);
const activeLevel = ref<"all" | OperationalAlertLevel>("all");
const activeKind = ref<string>("all");
const unreadOnly = ref(false);
const username = computed(() => props.username);

const {
  alerts,
  summary,
  loading,
  error,
  generatedAt,
  unreadCount,
  isRead,
  loadNotifications,
  markRead,
  markAllRead,
} = useNotifications({
  request: props.request,
  can: props.can,
  username,
});

const alertTitleKeys: Record<string, string> = {
  "maintenance:expired": "notifications.maintenanceExpired",
  "maintenance:expiring": "notifications.maintenanceExpiring",
  "license:expired": "notifications.licenseExpired",
  "license:expiring": "notifications.licenseExpiring",
  "license:over_limit": "notifications.licenseOverLimit",
  "fault:open": "notifications.faultOpen",
  "inventory:overdue": "notifications.inventoryOverdue",
  "spare:below_safety_stock": "notifications.spareBelowSafetyStock",
};

const kindLabelKeys: Record<string, string> = {
  fault: "notifications.kindFault",
  maintenance: "notifications.kindMaintenance",
  license: "notifications.kindLicense",
  inventory: "notifications.kindInventory",
  spare: "notifications.kindSpare",
};

const kindIcons: Record<string, Component> = {
  fault: Warning,
  maintenance: Timer,
  license: Key,
  inventory: DocumentChecked,
  spare: Box,
};

function alertTitle(alert: OperationalAlert) {
  return t(
    alertTitleKeys[`${alert.kind}:${alert.state}`] || "notifications.title",
  );
}

function alertKindIcon(kind: string): Component {
  return kindIcons[kind] || Bell;
}

function alertKindLabel(kind: string): string {
  return kindLabelKeys[kind] ? t(kindLabelKeys[kind]) : kind;
}

function alertSubject(alert: OperationalAlert) {
  if (alert.asset_no || alert.asset_name) {
    return t("notifications.assetReference", {
      assetNo: alert.asset_no || t("common.notAvailable"),
      assetName: alert.asset_name || t("common.notAvailable"),
    });
  }
  return (
    alert.name || alert.code || alert.reference || t("common.notAvailable")
  );
}

function formatDate(value: string | undefined) {
  if (!value) return "";
  return value.includes("T")
    ? formatSystemDateTime(value)
    : formatSystemDate(value);
}

const levelCounts = computed(() => {
  const counts = { critical: 0, warning: 0, notice: 0 };
  for (const item of alerts.value) {
    if (item.level === "critical") counts.critical += 1;
    else if (item.level === "warning") counts.warning += 1;
    else if (item.level === "notice") counts.notice += 1;
  }
  return counts;
});

function alertMeta(alert: OperationalAlert) {
  if (alert.kind === "license" && alert.state === "over_limit") {
    return t("notifications.licenseUsage", {
      used: alert.used_count ?? 0,
      authorized: alert.authorized_count ?? 0,
    });
  }
  if (alert.kind === "maintenance" || alert.kind === "license") {
    const days = alert.days_remaining ?? 0;
    if (days < 0)
      return t("notifications.dueDaysOverdue", { count: Math.abs(days) });
    if (days === 0) return t("notifications.dueToday");
    return t("notifications.dueInDays", { count: days });
  }
  if (alert.kind === "inventory") {
    const days = alert.days_overdue ?? 0;
    return days > 0
      ? t("notifications.dueDaysOverdue", { count: days })
      : t("notifications.inventoryOverdueToday");
  }
  if (alert.kind === "spare") {
    return t("notifications.stockUsage", {
      quantity: alert.quantity ?? 0,
      safetyStock: alert.safety_stock ?? 0,
    });
  }
  return formatDate(alert.occurred_at);
}

function alertContext(alert: OperationalAlert) {
  if (
    alert.kind === "license" &&
    alert.state !== "expired" &&
    alert.state !== "expiring"
  ) {
    return "";
  }
  if (alert.kind === "inventory") {
    return t("notifications.inventoryPending", {
      count: alert.pending_count ?? 0,
    });
  }
  if (alert.kind === "spare") return "";
  return alert.due_date ? formatDate(alert.due_date) : alert.reference || "";
}

function levelLabel(level: OperationalAlertLevel) {
  return t(`notifications.${level}`);
}

function alertActionLabel(alert: OperationalAlert) {
  return alert.kind === "license" || alert.kind === "spare"
    ? t("notifications.openRelatedList")
    : t("notifications.openDetails");
}

function alertAccessibleLabel(alert: OperationalAlert) {
  return [
    levelLabel(alert.level),
    alertTitle(alert),
    alertSubject(alert),
    alertContext(alert),
    alertMeta(alert),
  ]
    .filter(Boolean)
    .join(" · ");
}

const availableKinds = computed(() => {
  const counts = new Map<string, number>();
  for (const alert of alerts.value) {
    counts.set(alert.kind, (counts.get(alert.kind) || 0) + 1);
  }
  const order = ["fault", "maintenance", "license", "inventory", "spare"];
  return [...counts.entries()]
    .sort((a, b) => {
      const ia = order.indexOf(a[0]);
      const ib = order.indexOf(b[0]);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    })
    .map(([kind, count]) => ({ kind, count, label: alertKindLabel(kind) }));
});

const hasActiveFilter = computed(
  () => activeLevel.value !== "all" || activeKind.value !== "all" || unreadOnly.value,
);

const filteredAlerts = computed(() =>
  alerts.value.filter((alert) => {
    if (activeLevel.value !== "all" && alert.level !== activeLevel.value) return false;
    if (activeKind.value !== "all" && alert.kind !== activeKind.value) return false;
    if (unreadOnly.value && isRead(alert.id)) return false;
    return true;
  }),
);

function resetFilters() {
  activeLevel.value = "all";
  activeKind.value = "all";
  unreadOnly.value = false;
}

function handleSelect(alert: OperationalAlert) {
  markRead(alert.id);
  visible.value = false;
  emit("select", alert);
}

function handleMarkSingleRead(alert: OperationalAlert) {
  markRead(alert.id);
}

function handleMarkAllRead() {
  markAllRead();
}

watch(username, () => {
  visible.value = false;
  resetFilters();
});

watch(visible, (open) => {
  if (!open) return;
  void loadNotifications();
});

watch(availableKinds, (kinds) => {
  if (activeKind.value !== "all" && !kinds.some((k) => k.kind === activeKind.value)) {
    activeKind.value = "all";
  }
});

const showingLimitedAlerts = computed(
  () => summary.value.total > alerts.value.length,
);

onMounted(() => {
  void loadNotifications();
});
</script>

<template>
  <div class="notification-center-host">
    <el-button
      class="notification-center__trigger"
      text
      :aria-label="t('notifications.title')"
      :title="t('notifications.title')"
      @click="visible = true"
    >
      <el-badge
        class="notification-center__badge"
        :value="unreadCount"
        :max="99"
        :hidden="unreadCount === 0"
      >
        <el-icon class="header-control-icon"><Bell /></el-icon>
      </el-badge>
    </el-button>

    <el-drawer
      v-model="visible"
      class="notification-drawer"
      size="min(480px, 94vw)"
      append-to-body
      show-close
      :aria-label="t('notifications.title')"
    >
      <template #header>
        <div class="notification-drawer__header">
          <div class="notification-drawer__title-group">
            <h2 class="el-drawer__title">{{ t("notifications.title") }}</h2>
            <span
              class="notification-drawer__count"
              :class="{ 'is-unread': unreadCount > 0 }"
            >
              {{
                unreadCount
                  ? t("notifications.unread", { count: unreadCount })
                  : t("notifications.total", { count: summary.total })
              }}
            </span>
          </div>
          <div class="notification-drawer__header-actions">
            <el-button
              text
              size="small"
              :disabled="!unreadCount"
              @click="handleMarkAllRead"
            >
              {{ t("notifications.markAllRead") }}
            </el-button>
          </div>
        </div>
      </template>

      <div class="notification-drawer__body">
        <div class="notification-drawer__toolbar">
          <div class="notification-drawer__levels" role="group" :aria-label="t('notifications.title')">
            <button
              type="button"
              class="notification-filter-pill"
              :class="{ 'is-active': activeLevel === 'all' }"
              @click="activeLevel = 'all'"
            >
              <span>{{ t("notifications.allLevels") }}</span>
              <em>{{ alerts.length }}</em>
            </button>
            <button
              type="button"
              class="notification-filter-pill is-critical"
              :class="{ 'is-active': activeLevel === 'critical', 'is-empty': levelCounts.critical === 0 }"
              @click="activeLevel = activeLevel === 'critical' ? 'all' : 'critical'"
            >
              <i aria-hidden="true"></i>
              <span>{{ levelLabel("critical") }}</span>
              <em>{{ levelCounts.critical }}</em>
            </button>
            <button
              type="button"
              class="notification-filter-pill is-warning"
              :class="{ 'is-active': activeLevel === 'warning', 'is-empty': levelCounts.warning === 0 }"
              @click="activeLevel = activeLevel === 'warning' ? 'all' : 'warning'"
            >
              <i aria-hidden="true"></i>
              <span>{{ levelLabel("warning") }}</span>
              <em>{{ levelCounts.warning }}</em>
            </button>
            <button
              type="button"
              class="notification-filter-pill is-notice"
              :class="{ 'is-active': activeLevel === 'notice', 'is-empty': levelCounts.notice === 0 }"
              @click="activeLevel = activeLevel === 'notice' ? 'all' : 'notice'"
            >
              <i aria-hidden="true"></i>
              <span>{{ levelLabel("notice") }}</span>
              <em>{{ levelCounts.notice }}</em>
            </button>
          </div>

          <button
            type="button"
            class="notification-unread-toggle"
            :class="{ 'is-active': unreadOnly }"
            :aria-pressed="unreadOnly"
            @click="unreadOnly = !unreadOnly"
          >
            {{ t("notifications.unreadOnly") }}
          </button>
        </div>

        <div v-if="availableKinds.length > 1" class="notification-drawer__kinds">
          <button
            type="button"
            class="notification-kind-chip"
            :class="{ 'is-active': activeKind === 'all' }"
            @click="activeKind = 'all'"
          >
            {{ t("notifications.allKinds") }}
          </button>
          <button
            v-for="item in availableKinds"
            :key="item.kind"
            type="button"
            class="notification-kind-chip"
            :class="{ 'is-active': activeKind === item.kind }"
            @click="activeKind = activeKind === item.kind ? 'all' : item.kind"
          >
            <span>{{ item.label }}</span>
            <em>{{ item.count }}</em>
          </button>
        </div>

        <div
          v-if="showingLimitedAlerts"
          class="notification-drawer__notice"
          aria-live="polite"
        >
          {{
            t("notifications.showingFirst", {
              shown: alerts.length,
              total: summary.total,
            })
          }}
        </div>

        <div class="notification-drawer__scroll">
          <div v-if="error && alerts.length" class="notification-drawer__state">
            <el-alert :title="error" type="error" :closable="false" show-icon />
            <el-button type="primary" plain size="small" @click="loadNotifications(true)">
              {{ t("common.retry") }}
            </el-button>
          </div>
          <div v-if="loading && !alerts.length" class="notification-drawer__skeleton">
            <el-skeleton :rows="6" animated />
          </div>
          <div v-else-if="error && !alerts.length" class="notification-drawer__state">
            <el-alert :title="error" type="error" :closable="false" show-icon />
            <el-button type="primary" plain size="small" @click="loadNotifications(true)">
              {{ t("common.retry") }}
            </el-button>
          </div>
          <div v-else-if="filteredAlerts.length" class="notification-drawer__list">
            <div
              v-for="alert in filteredAlerts"
              :key="alert.id"
              class="notification-item"
              :class="[`is-${alert.level}`, { 'is-read': isRead(alert.id) }]"
              role="button"
              tabindex="0"
              :aria-label="alertAccessibleLabel(alert)"
              :title="alertActionLabel(alert)"
              @click="handleSelect(alert)"
              @keydown.enter.prevent="handleSelect(alert)"
              @keydown.space.prevent="handleSelect(alert)"
            >
              <span class="notification-item__icon" aria-hidden="true">
                <el-icon><component :is="alertKindIcon(alert.kind)" /></el-icon>
              </span>
              <div class="notification-item__body">
                <div class="notification-item__top">
                  <span class="notification-item__title-wrap">
                    <i
                      v-if="!isRead(alert.id)"
                      class="notification-item__unread-dot"
                      aria-hidden="true"
                    ></i>
                    <strong>{{ alertTitle(alert) }}</strong>
                  </span>
                  <span class="notification-item__meta">{{ alertMeta(alert) }}</span>
                </div>
                <div class="notification-item__subject" :title="alertSubject(alert)">
                  {{ alertSubject(alert) }}
                </div>
                <div v-if="alertContext(alert)" class="notification-item__context">
                  {{ alertContext(alert) }}
                </div>
              </div>
              <button
                v-if="!isRead(alert.id)"
                type="button"
                class="notification-item__read-btn"
                :title="t('notifications.markRead')"
                :aria-label="t('notifications.markRead')"
                @click.stop="handleMarkSingleRead(alert)"
              >
                <el-icon aria-hidden="true"><Check /></el-icon>
              </button>
            </div>
          </div>
          <div v-else class="notification-drawer__empty">
            <el-empty
              :description="hasActiveFilter ? t('notifications.noFilteredAlerts') : t('notifications.noAlerts')"
              :image-size="56"
            >
              <el-button v-if="hasActiveFilter" text type="primary" @click="resetFilters">
                {{ t("notifications.resetFilter") }}
              </el-button>
            </el-empty>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="notification-drawer__footer">
          <div class="notification-drawer__footer-meta">
            <span v-if="generatedAt">{{
              t("notifications.updatedAt", { time: formatDate(generatedAt) })
            }}</span>
            <span class="notification-drawer__scope">{{ t("dataScope.alertHint") }}</span>
          </div>
          <el-button
            text
            type="primary"
            :icon="Refresh"
            :loading="loading"
            @click="loadNotifications(true)"
          >
            {{ t("notifications.refresh") }}
          </el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped>
.notification-center-host {
  display: inline-flex;
  align-items: center;
}

.notification-center__trigger {
  width: 34px;
  height: 34px;
  min-height: 34px;
  padding: 0;
  border-radius: var(--radius-md);
  color: var(--el-text-color-secondary);
}

.notification-center__trigger:hover,
.notification-center__trigger:focus-visible {
  color: var(--el-color-primary);
  background: var(--el-fill-color-light);
}

.notification-center__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.notification-center__badge :deep(.el-badge__content.is-fixed) {
  top: 2px;
  right: 4px;
  height: 16px;
  padding: 0 5px;
  font-size: 10px;
  line-height: 15px;
}
</style>

<style>
.notification-drawer .el-drawer__header {
  margin-bottom: 0;
  padding: 16px 20px 14px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.notification-drawer .el-drawer__body {
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
}

.notification-drawer .el-drawer__footer {
  padding: 12px 20px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.notification-drawer__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  min-width: 0;
  padding-right: 8px;
}

.notification-drawer__title-group {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.notification-drawer__title-group .el-drawer__title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  line-height: 22px;
}

.notification-drawer__count {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
  white-space: nowrap;
}

.notification-drawer__count.is-unread {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 500;
}

.notification-drawer__header-actions {
  flex: 0 0 auto;
}

.notification-drawer__body {
  display: flex;
  flex: 1 1 auto;
  min-height: 0;
  flex-direction: column;
}

.notification-drawer__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
}

.notification-drawer__levels {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.notification-filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 9px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 999px;
  background: transparent;
  color: var(--el-text-color-regular);
  font: inherit;
  font-size: var(--font-size-xs);
  line-height: 16px;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.notification-filter-pill i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.notification-filter-pill.is-critical i {
  background: var(--el-color-danger);
}

.notification-filter-pill.is-warning i {
  background: var(--el-color-warning);
}

.notification-filter-pill.is-notice i {
  background: var(--el-color-primary);
}

.notification-filter-pill em {
  font-style: normal;
  font-variant-numeric: tabular-nums;
  color: var(--el-text-color-secondary);
}

.notification-filter-pill.is-empty {
  opacity: 0.55;
}

.notification-filter-pill:hover {
  border-color: var(--el-border-color);
  background: var(--el-fill-color-light);
}

.notification-filter-pill.is-active {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 500;
  opacity: 1;
}

.notification-filter-pill.is-active em {
  color: var(--el-color-primary);
}

.notification-unread-toggle {
  padding: 4px 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 999px;
  background: transparent;
  color: var(--el-text-color-secondary);
  font: inherit;
  font-size: var(--font-size-xs);
  line-height: 16px;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.notification-unread-toggle:hover {
  border-color: var(--el-border-color);
  color: var(--el-text-color-primary);
}

.notification-unread-toggle.is-active {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary);
  color: #fff;
}

.notification-drawer__kinds {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding: 8px 20px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
}

.notification-kind-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--el-text-color-secondary);
  font: inherit;
  font-size: var(--font-size-xs);
  line-height: 18px;
  cursor: pointer;
  transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease;
}

.notification-kind-chip em {
  font-style: normal;
  font-variant-numeric: tabular-nums;
  opacity: 0.75;
}

.notification-kind-chip:hover {
  color: var(--el-text-color-primary);
  background: var(--el-bg-color);
}

.notification-kind-chip.is-active {
  border-color: var(--el-border-color-light);
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
  font-weight: 500;
}

.notification-drawer__notice {
  padding: 8px 20px;
  border-bottom: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 18px;
}

.notification-drawer__scroll {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  padding: 10px 14px;
}

.notification-drawer__skeleton {
  padding: 12px 6px;
}

.notification-drawer__state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 24px 12px;
}

.notification-drawer__empty {
  display: grid;
  place-items: center;
  min-height: 220px;
}

.notification-drawer__list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.notification-item {
  position: relative;
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) auto;
  align-items: start;
  gap: 10px;
  padding: 11px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  background: var(--el-color-primary-light-9);
  background: color-mix(in srgb, var(--el-color-primary-light-9) 42%, var(--el-bg-color));
  cursor: pointer;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}

.notification-item.is-read {
  background: transparent;
}

.notification-item:hover,
.notification-item:focus-visible {
  border-color: var(--el-border-color-light);
  background: var(--el-fill-color-light);
  outline: none;
}

.notification-item__icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: var(--radius-sm);
  font-size: 16px;
  color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}

.notification-item.is-critical .notification-item__icon {
  color: var(--el-color-danger);
  background: #fff0ef;
}

.notification-item.is-warning .notification-item__icon {
  color: var(--el-color-warning);
  background: #fff5e8;
}

.notification-item.is-read .notification-item__icon {
  opacity: 0.72;
}

.notification-item__body {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.notification-item__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
}

.notification-item__title-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.notification-item__unread-dot {
  flex: 0 0 6px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
}

.notification-item__title-wrap strong {
  overflow: hidden;
  color: var(--el-text-color-primary);
  font-size: var(--font-size-base);
  font-weight: 600;
  line-height: 20px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notification-item.is-read .notification-item__title-wrap strong {
  color: var(--el-text-color-regular);
  font-weight: 500;
}

.notification-item__meta {
  flex: 0 0 auto;
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  line-height: 17px;
  white-space: nowrap;
}

.notification-item.is-critical .notification-item__meta {
  background: #fff0ef;
  color: var(--el-color-danger);
}

.notification-item.is-warning .notification-item__meta {
  background: #fff5e8;
  color: var(--el-color-warning-dark-2, var(--el-color-warning));
}

.notification-item__subject {
  overflow: hidden;
  color: var(--el-text-color-regular);
  font-size: var(--font-size-xs);
  line-height: 18px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notification-item__context {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 17px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notification-item__read-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  margin-top: 2px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--el-text-color-placeholder);
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.14s ease, color 0.14s ease, background-color 0.14s ease, border-color 0.14s ease;
}

.notification-item:hover .notification-item__read-btn,
.notification-item:focus-within .notification-item__read-btn {
  opacity: 1;
}

.notification-item__read-btn:hover {
  border-color: var(--el-border-color-light);
  background: var(--el-bg-color);
  color: var(--el-color-primary);
}

.notification-drawer__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}

.notification-drawer__footer-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 2px;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 16px;
}

.notification-drawer__scope {
  overflow: hidden;
  color: var(--el-text-color-placeholder);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 560px) {
  .notification-item__read-btn {
    opacity: 1;
  }

  .notification-item__top {
    flex-wrap: wrap;
    gap: 4px;
  }
}
</style>
