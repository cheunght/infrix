import { ref, type Ref } from "vue";
import { fieldErrorsToText, normalizeApiError } from "../../error-handling";
import { revisionHeaders } from "../../revision";
import { systemSettingsState } from "../../system-settings";
import type { Rack, RackFormState, RackStatus, ServerRoom } from "../../types";
import { tr, type FacilitiesDeps, type FacilityHelpers } from "./shared";

export interface RackCrudDeps {
  serverRooms: Ref<ServerRoom[]>;
  racks: Ref<Rack[]>;
  selectedDataCenter: Ref<number | null>;
  selectedRoom: Ref<number | null>;
  selectedRack: Ref<string>;
  focusedRackId: Ref<number | null>;
  loadRackView: () => Promise<boolean | undefined>;
  refreshLocationManagement: () => Promise<boolean>;
  clearRackSelection: () => void;
}

export function useRackCrud(
  deps: FacilitiesDeps,
  helpers: FacilityHelpers,
  state: RackCrudDeps,
) {
  const { setActionMessage, setActionError, watchFormFieldErrors } = helpers;

  const showRackModal = ref(false);
  const editingRack = ref<Rack | null>(null);
  const rackForm = ref<RackFormState>({
    room: "",
    code: "",
    name: "",
    rack_type: "标准机柜",
    owner_name: "",
    notes: "",
    total_u: systemSettingsState.defaultRackTotalU || 45,
    status: "in_use",
  });
  const rackFormFieldErrors = ref<Record<string, string>>({});
  const rackSaving = ref(false);
  const deletingRackId = ref<number | null>(null);
  const updatingRackId = ref<number | null>(null);
  const exportingRackLayout = ref(false);

  watchFormFieldErrors(rackForm, rackFormFieldErrors, [
    "room",
    "code",
    "name",
    "rack_type",
    "owner_name",
    "notes",
    "total_u",
    "status",
  ]);

  function clearRackFormErrors() {
    rackFormFieldErrors.value = {};
  }

  function rackFormDefaults(room?: ServerRoom): RackFormState {
    return {
      room: room ? String(room.id) : "",
      code: "",
      name: "",
      rack_type: "标准机柜",
      owner_name: "",
      notes: "",
      total_u: systemSettingsState.defaultRackTotalU || 45,
      status: "in_use",
    };
  }

  function openRackModal(rack?: Rack, room?: ServerRoom) {
    if (!deps.can("racks.manage")) return;
    editingRack.value = rack || null;
    clearRackFormErrors();
    if (rack) {
      rackForm.value = {
        room: String(rack.room),
        code: rack.code || "",
        name: rack.name || "",
        rack_type: rack.rack_type || "标准机柜",
        owner_name: rack.owner_name || "",
        notes: rack.notes || "",
        total_u: Number(rack.total_u) || systemSettingsState.defaultRackTotalU || 45,
        status: (rack.status === "reserved" || rack.status === "disabled" ? rack.status : "in_use"),
      };
    } else {
      const currentRoom = room || state.serverRooms.value.find((item) => String(item.id) === String(state.selectedRoom.value));
      rackForm.value = rackFormDefaults(currentRoom);
    }
    showRackModal.value = true;
  }

  function extractRackFormErrors(error: unknown) {
    const normalized = normalizeApiError(error);
    return {
      fields: fieldErrorsToText(normalized.fieldErrors, [
        "room",
        "code",
        "name",
        "rack_type",
        "owner_name",
        "notes",
        "total_u",
        "status",
      ]),
      message: normalized.message,
    };
  }

  async function refreshRackDataAfterMutation() {
    if (deps.page.value === "racks" && deps.rackSection.value === "view") {
      const previousFocusedRackId = state.focusedRackId.value;
      if (await state.loadRackView() === false) throw new Error(tr("facility.resourceRefreshFailed"));
      if (previousFocusedRackId && state.racks.value.some((rack) => rack.id === previousFocusedRackId)) {
        state.focusedRackId.value = previousFocusedRackId;
      }
      return;
    }
    if (!(await state.refreshLocationManagement())) throw new Error(tr("facility.resourceRefreshFailed"));
  }

  async function saveRack() {
    if (!deps.can("racks.manage")) return;
    if (rackSaving.value) return;
    rackSaving.value = true;
    clearRackFormErrors();
    const form = rackForm.value;
    const payload = {
      room: Number(form.room),
      code: form.code.trim(),
      name: form.name.trim(),
      rack_type: form.rack_type.trim(),
      owner_name: form.owner_name.trim(),
      notes: form.notes.trim(),
      total_u: Number(form.total_u),
      status: form.status,
    };
    try {
      const path = editingRack.value ? `/racks/${editingRack.value.id}/` : "/racks/";
      await deps.request(path, {
        method: editingRack.value ? "PATCH" : "POST",
        headers: revisionHeaders(editingRack.value),
        body: JSON.stringify(payload),
      });
      showRackModal.value = false;
      editingRack.value = null;
      setActionMessage(tr("facility.rackSaved"));
      try {
        await refreshRackDataAfterMutation();
      } catch {
        setActionMessage(tr("facility.rackSavedRefreshFailed"), "error");
      }
    } catch (error) {
      const parsed = extractRackFormErrors(error);
      rackFormFieldErrors.value = parsed.fields;
      setActionMessage(parsed.message, "error");
    } finally {
      rackSaving.value = false;
    }
  }

  async function updateRackStatus(rack: Rack, status: RackStatus) {
    if (!deps.can("racks.manage")) return;
    if (updatingRackId.value === rack.id || rack.status === status) return;
    if (status !== "in_use" && rack.allocations.length) {
      const statusLabel = status === "reserved" ? tr("status.reserved") : tr("status.disabled");
      if (!(await deps.confirmAction(tr("facility.rackStatusConfirm", { code: rack.code, count: rack.allocations.length, status: statusLabel })))) return;
    }
    updatingRackId.value = rack.id;
    try {
      await deps.request(`/racks/${rack.id}/`, {
        method: "PATCH",
        headers: revisionHeaders(rack),
        body: JSON.stringify({ status }),
      });
      setActionMessage(tr("facility.rackStatusUpdated"));
      try {
        await refreshRackDataAfterMutation();
      } catch {
        setActionMessage(tr("facility.rackStatusRefreshFailed"), "error");
      }
    } catch (error) {
      setActionError(error, tr("facility.rackStatusFailed"));
    } finally {
      updatingRackId.value = null;
    }
  }

  async function deleteRack(rack: Rack) {
    if (!deps.can("racks.manage")) return;
    if (deletingRackId.value === rack.id) return;
    const roomLabel = `${rack.data_center_name || tr("common.unknownDataCenter")} / ${rack.server_room_name || tr("common.unknownRoom")}`;
    if (!(await deps.confirmAction(tr("facility.rackDeleteConfirm", { code: rack.code, location: roomLabel })))) return;
    deletingRackId.value = rack.id;
    try {
      await deps.request(`/racks/${rack.id}/`, { method: "DELETE" });
      if (state.focusedRackId.value === rack.id) state.clearRackSelection();
      if (state.selectedRack.value === rack.code) state.selectedRack.value = "";
      setActionMessage(tr("facility.rackDeleted"));
      try {
        await refreshRackDataAfterMutation();
      } catch {
        setActionMessage(tr("facility.rackDeletedRefreshFailed"), "error");
      }
    } catch (error) {
      setActionError(error, tr("facility.rackDeleteFailed"));
    } finally {
      deletingRackId.value = null;
    }
  }

  async function exportRackLayout() {
    if (!deps.can("racks.export")) return;
    if (exportingRackLayout.value) return;
    exportingRackLayout.value = true;
    try {
      const params = new URLSearchParams();
      if (state.selectedDataCenter.value !== null) params.set("room__data_center", String(state.selectedDataCenter.value));
      if (state.selectedRoom.value !== null) params.set("room", String(state.selectedRoom.value));
      const query = params.toString();
      const exportPath = query ? `/reports/racks/export/?${query}` : "/reports/racks/export/";
      await deps.download(exportPath, "rack-layout.xlsx");
    } catch (error) {
      setActionError(error, tr("facility.rackLayoutExportFailed"));
    } finally {
      exportingRackLayout.value = false;
    }
  }

  return {
    showRackModal,
    editingRack,
    rackForm,
    rackFormFieldErrors,
    rackSaving,
    deletingRackId,
    updatingRackId,
    exportingRackLayout,
    openRackModal,
    saveRack,
    updateRackStatus,
    deleteRack,
    clearRackFormErrors,
    exportRackLayout,
  };
}
