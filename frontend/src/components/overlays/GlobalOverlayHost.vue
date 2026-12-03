<script setup lang="ts">
import { computed, ref, type Ref } from "vue";
import type { useAssets } from "../../composables/useAssets";
import type { useFacilities } from "../../composables/useFacilities";
import type { useLicenses } from "../../composables/useLicenses";
import type { useRepairs } from "../../composables/useRepairs";
import AssetDetailDrawer from "../AssetDetailDrawer.vue";
import AssetDisposalDialog from "../AssetDisposalDialog.vue";
import AssetFormDialog from "../AssetFormDialog.vue";
import AccountDialogs, { type OverlayAuthContext } from "./AccountDialogs.vue";
import AssetImportDialog from "./AssetImportDialog.vue";
import FacilityFormDialogs from "./FacilityFormDialogs.vue";
import LicenseFormDialog from "./LicenseFormDialog.vue";
import RepairDialogs from "./RepairDialogs.vue";
import type { AssetAttachmentContext, AssetFormContext, PageContext, RequestFn } from "../../page-context";
import type { AssetDetail, AssetDisposalInput, Page } from "../../types";

type AssetsState = ReturnType<typeof useAssets>;
type FacilitiesState = ReturnType<typeof useFacilities>;
type LicensesState = ReturnType<typeof useLicenses>;
type RepairsState = ReturnType<typeof useRepairs>;

const props = defineProps<{
  request: RequestFn;
  assetContext: PageContext;
  assetDetail: {
    page: Ref<Page>;
    showAssetDetail: Ref<boolean>;
    detailAsset: Ref<AssetDetail | null>;
    detailLoading: Ref<boolean>;
    detailError: Ref<string>;
  };
  assets: AssetsState;
  facilities: FacilitiesState;
  licenses: LicensesState;
  repairs: RepairsState;
  auth: OverlayAuthContext;
  locateAssetInRack?: (asset: AssetDetail) => void;
}>();

const assetFormContext: AssetFormContext = props.assetContext;
const showAssetDisposalDialog = ref(false);

const {
  page,
  showAssetDetail,
  detailAsset,
  detailLoading,
  detailError,
} = props.assetDetail;

const {
  openAssetEditor,
  retryAssetDetail,
  assetDisposalSaving,
  assetDisposalError,
  assetDisposalFieldErrors,
  disposeAsset,
  clearAssetDisposalErrors,
} = props.assets;

const assetAttachmentContext = computed<AssetAttachmentContext>(() => ({
  request: props.request,
  download: props.assetContext.downloadFile,
  confirmAction: props.assetContext.confirmAction,
  canView: props.assetContext.can("assets.view"),
  canManage: props.assetContext.can("assets.manage"),
}));

const canEditAsset = computed(() => props.assetContext.can("assets.manage"));
const canDisposeAsset = computed(() => canEditAsset.value && detailAsset.value?.status !== "retired");
const canReportFaultAsset = computed(
  () => props.assetContext.can("faults.manage") && !detailAsset.value?.archived_at && detailAsset.value?.status !== "retired",
);
const ledgerSiblingIds = computed(() =>
  page.value === "ledger" ? props.assets.assets.value.map((item) => item.id) : [],
);
const locateRackHandler = computed(() =>
  props.locateAssetInRack && props.assetContext.can("racks.view")
    ? props.locateAssetInRack
    : null,
);

function reportFaultForCurrentAsset() {
  const assetId = detailAsset.value?.id;
  if (assetId && canReportFaultAsset.value) {
    props.repairs.openFaultModal(assetId);
  }
}

function openAssetDisposalDialog() {
  if (!detailAsset.value || !canDisposeAsset.value) return;
  clearAssetDisposalErrors();
  showAssetDisposalDialog.value = true;
}

async function submitAssetDisposal(payload: AssetDisposalInput) {
  const assetId = detailAsset.value?.id;
  if (!assetId) return;
  const completed = await disposeAsset(assetId, payload);
  if (completed) showAssetDisposalDialog.value = false;
}

function editCurrentAsset() {
  const assetId = detailAsset.value?.id;
  if (assetId) void openAssetEditor(assetId);
}
</script>

<template>
  <AssetFormDialog :context="assetFormContext" />
  <AccountDialogs :request="request" :auth="auth" />
  <LicenseFormDialog :request="request" :licenses="licenses" />
  <RepairDialogs :request="request" :asset-context="assetContext" :assets="assets" :repairs="repairs" />
  <AssetImportDialog :assets="assets" />
  <FacilityFormDialogs :request="request" :facilities="facilities" />

  <AssetDetailDrawer
    v-if="page !== 'racks'"
    v-model="showAssetDetail"
    :asset="detailAsset"
    :loading="detailLoading"
    :error="detailError"
    :can-edit="canEditAsset"
    :can-dispose="canDisposeAsset"
    :can-report-fault="canReportFaultAsset"
    :retry="retryAssetDetail"
    :responsibility-context="assets"
    :responsibility-history-context="assets"
    :inventory-history-context="assets"
    :audit-history-context="assets"
    :attachment-context="assetAttachmentContext"
    :locate-rack="locateRackHandler"
    :sibling-ids="ledgerSiblingIds"
    @navigate="props.assets.openAssetDetail($event)"
    @edit="editCurrentAsset"
    @dispose="openAssetDisposalDialog"
    @report-fault="reportFaultForCurrentAsset"
    @closed="detailAsset = null"
  />
  <AssetDisposalDialog
    v-model="showAssetDisposalDialog"
    :asset="detailAsset"
    :saving="assetDisposalSaving"
    :error="assetDisposalError"
    :field-errors="assetDisposalFieldErrors"
    @submit="submitAssetDisposal"
  />
</template>
