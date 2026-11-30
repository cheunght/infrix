import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type Ref, type WatchSource } from "vue";
import { ElMessageBox } from "element-plus/es/components/message-box/index.mjs";
import { useI18n } from "vue-i18n";

export interface UseUnsavedDialogGuardOptions {
  visible: Ref<boolean>;
  saving: Ref<boolean>;
  loading?: Readonly<Ref<boolean>>;
  snapshot: () => string;
  resetOn?: WatchSource[];
}

export function useUnsavedDialogGuard(options: UseUnsavedDialogGuardOptions) {
  const { visible, saving, loading, snapshot, resetOn = [] } = options;
  const { t } = useI18n();
  const baseline = ref<string | null>(null);
  let captureToken = 0;

  function scheduleBaselineCapture() {
    const token = ++captureToken;
    baseline.value = null;
    if (!visible.value || loading?.value) return;
    void nextTick(() => {
      if (token !== captureToken || !visible.value || loading?.value) return;
      baseline.value = snapshot();
    });
  }

  watch(
    [visible, () => Boolean(loading?.value), ...resetOn],
    ([isVisible, isLoading]) => {
      if (!isVisible) {
        captureToken += 1;
        baseline.value = null;
        return;
      }
      if (isLoading) {
        captureToken += 1;
        baseline.value = null;
        return;
      }
      scheduleBaselineCapture();
    },
    { immediate: true },
  );

  const isDirty = computed(() =>
    Boolean(
      visible.value &&
      !loading?.value &&
      baseline.value !== null &&
      snapshot() !== baseline.value,
    ),
  );

  async function confirmClose(): Promise<boolean> {
    if (saving.value) return false;
    if (!isDirty.value) return true;
    try {
      await ElMessageBox.confirm(
        t("common.unsavedChangesConfirm"),
        t("common.unsavedChangesTitle"),
        {
          type: "warning",
          confirmButtonText: t("common.discardAndClose"),
          cancelButtonText: t("common.cancel"),
        },
      );
      return true;
    } catch {
      return false;
    }
  }

  async function requestClose(onClose?: () => void) {
    if (await confirmClose()) {
      if (onClose) onClose();
      else visible.value = false;
    }
  }

  function handleBeforeUnload(event: BeforeUnloadEvent) {
    if (!isDirty.value) return;
    event.preventDefault();
    event.returnValue = "";
  }

  onMounted(() => window.addEventListener("beforeunload", handleBeforeUnload));
  onBeforeUnmount(() => window.removeEventListener("beforeunload", handleBeforeUnload));

  return {
    isDirty,
    confirmClose,
    requestClose,
    resetBaseline: scheduleBaselineCapture,
  };
}
