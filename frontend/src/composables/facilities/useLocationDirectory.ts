import { ref } from "vue";
import { isAbortError } from "../../api";
import { revisionHeaders } from "../../revision";
import type { DataCenter, FacilitySummary, ServerRoom } from "../../types";
import type { LocationStatusFilter, LocationTypeFilter } from "../../router";
import { tr, type FacilitiesDeps, type FacilityHelpers } from "./shared";

export function useLocationDirectory(deps: FacilitiesDeps, helpers: FacilityHelpers) {
  const {
    setActionMessage,
    setActionError,
    requestErrorMessage,
    watchFormFieldErrors,
    extractFormErrors,
    loadAllPages,
  } = helpers;

  const dataCenters = ref<DataCenter[]>([]);
  const serverRooms = ref<ServerRoom[]>([]);
  const facilitySummary = ref<FacilitySummary | null>(null);
  const locationManagementLoading = ref(false);
  const locationManagementError = ref("");
  const locationManagementRequestId = ref(0);
  const locationSearch = ref("");
  const locationType = ref<LocationTypeFilter>("");
  const locationStatus = ref<LocationStatusFilter>("");
  const locationDataCenter = ref("");
  const dataCenterActionId = ref<number | null>(null);
  const updatingRoomId = ref<number | null>(null);

  const showDataCenterModal = ref(false);
  const editingDataCenter = ref<DataCenter | null>(null);
  const dataCenterForm = ref({ name: "", address: "", is_active: true });
  const dataCenterSaving = ref(false);
  const dataCenterFormErrors = ref<Record<string, string>>({});

  const showRoomModal = ref(false);
  const editingRoom = ref<ServerRoom | null>(null);
  const roomForm = ref({
    data_center: "",
    name: "",
    owner_name: "",
    contact_phone: "",
    notes: "",
    is_active: true,
  });
  const roomSaving = ref(false);
  const roomFormErrors = ref<Record<string, string>>({});

  watchFormFieldErrors(dataCenterForm, dataCenterFormErrors, ["name", "address", "is_active"]);
  watchFormFieldErrors(roomForm, roomFormErrors, [
    "data_center",
    "name",
    "owner_name",
    "contact_phone",
    "notes",
    "is_active",
  ]);

  async function loadDataCenters(version = deps.beginLoad()): Promise<boolean> {
    if (!deps.can("racks.view")) return false;
    try {
      const result = await loadAllPages<DataCenter>(
        "/data-centers/?page_size=50&is_active=true",
        version,
      );
      if (deps.isCurrentLoad(version)) {
        dataCenters.value = result || [];
      }
      return deps.isCurrentLoad(version);
    } catch (error) {
      if (!isAbortError(error)) throw error;
      return false;
    }
  }

  async function loadServerRooms(version = deps.beginLoad()) {
    if (!deps.can("racks.view")) return false;
    try {
      // Keep the full active room dictionary available to the rack editor so
      // a correction can move a rack across data centers even when the rack
      // view itself is filtered to one data center.  Presentation filters are
      // applied by roomOptions and rackListPath, not by this relation cache.
      const params = new URLSearchParams({ page_size: "50", is_active: "true" });
      const result = await loadAllPages<ServerRoom>(
        `/server-rooms/?${params.toString()}`,
        version,
      );
      if (deps.isCurrentLoad(version) && result) {
        serverRooms.value = result;
      }
    } catch (error) {
      if (!isAbortError(error)) throw error;
    }
  }

  async function loadLocationManagement(version = deps.beginLoad()): Promise<boolean> {
    if (!deps.can("racks.view")) return false;
    const requestId = ++locationManagementRequestId.value;
    if (deps.isCurrentLoad(version)) {
      locationManagementLoading.value = true;
      locationManagementError.value = "";
    }
    const [dataCentersResult, roomsResult, summaryResult] = await Promise.allSettled([
      loadAllPages<DataCenter>("/data-centers/?page_size=50&is_active=all", version),
      loadAllPages<ServerRoom>("/server-rooms/?page_size=50&is_active=all", version),
      deps.request<FacilitySummary>("/facilities/summary/"),
    ]);
    if (!deps.isCurrentLoad(version) || requestId !== locationManagementRequestId.value) return true;

    const dataCenterError = dataCentersResult.status === "rejected"
      ? requestErrorMessage(dataCentersResult.reason, tr("facility.dataCenterLoadFailed"))
      : "";
    const roomError = roomsResult.status === "rejected"
      ? requestErrorMessage(roomsResult.reason, tr("facility.roomLoadFailed"))
      : "";
    if (dataCentersResult.status === "fulfilled") dataCenters.value = dataCentersResult.value;
    if (roomsResult.status === "fulfilled") serverRooms.value = roomsResult.value;
    if (summaryResult.status === "fulfilled") facilitySummary.value = summaryResult.value;
    // Capacity is optional enrichment: a summary failure must not hide the
    // real DataCenter/Room rows or turn a successful list load into an error.
    locationManagementError.value = dataCenterError || roomError;
    locationManagementLoading.value = false;
    return !locationManagementError.value;
  }

  async function refreshLocationManagement(): Promise<boolean> {
    const version = deps.beginLoad();
    return loadLocationManagement(version);
  }

  function openDataCenterModal(dataCenter?: DataCenter) {
    if (!deps.can("racks.manage")) return;
    editingDataCenter.value = dataCenter || null;
    dataCenterFormErrors.value = {};
    dataCenterForm.value = dataCenter
      ? {
          name: dataCenter.name,
          address: dataCenter.address || "",
          is_active: dataCenter.is_active !== false,
        }
      : { name: "", address: "", is_active: true };
    showDataCenterModal.value = true;
  }

  async function saveDataCenter() {
    if (!deps.can("racks.manage")) return;
    if (dataCenterSaving.value) return;
    dataCenterSaving.value = true;
    dataCenterFormErrors.value = {};
    dataCenterForm.value.name = dataCenterForm.value.name.trim();
    dataCenterForm.value.address = dataCenterForm.value.address.trim();
    try {
      const path = editingDataCenter.value
        ? `/data-centers/${editingDataCenter.value.id}/`
        : "/data-centers/";
      await deps.request(path, {
        method: editingDataCenter.value ? "PATCH" : "POST",
        headers: revisionHeaders(editingDataCenter.value),
        body: JSON.stringify(dataCenterForm.value),
      });
      showDataCenterModal.value = false;
      setActionMessage(tr("facility.dataCenterSaved"));
      try {
        if (!(await refreshLocationManagement())) throw new Error(tr("common.retryLater"));
      } catch {
        setActionMessage(tr("facility.dataCenterSavedRefreshFailed"), "error");
      }
    } catch (error) {
      dataCenterFormErrors.value = extractFormErrors(error, ["name", "address", "is_active"]);
      setActionError(error, tr("facility.dataCenterSaveFailed"));
    } finally {
      dataCenterSaving.value = false;
    }
  }

  function dataCenterHasAssociations(dataCenter: DataCenter) {
    return Boolean(dataCenter.rooms_count || dataCenter.assets_count);
  }

  async function updateDataCenterStatus(dataCenter: DataCenter, isActive: boolean) {
    if (!deps.can("racks.manage")) return;
    if (dataCenterActionId.value === dataCenter.id || dataCenter.is_active === isActive) return;
    dataCenterActionId.value = dataCenter.id;
    try {
      try {
        await deps.request(`/data-centers/${dataCenter.id}/`, {
          method: "PATCH",
          headers: revisionHeaders(dataCenter),
          body: JSON.stringify({ is_active: isActive }),
        });
      } catch (error) {
        setActionError(error, tr("facility.dataCenterStatusFailed"));
        return;
      }
      const successMessage = isActive ? tr("facility.dataCenterEnabled") : tr("facility.dataCenterDisabled");
      setActionMessage(successMessage);
      try {
        if (!(await refreshLocationManagement())) throw new Error(tr("common.retryLater"));
      } catch {
        setActionMessage(`${successMessage}；${tr("common.refreshFailed")}，${tr("common.retry")}`, "error");
      }
    } finally {
      dataCenterActionId.value = null;
    }
  }

  async function deleteDataCenter(dataCenter: DataCenter) {
    if (!deps.can("racks.manage")) return;
    if (dataCenterHasAssociations(dataCenter)) {
      setActionMessage(tr("facility.dataCenterHasAssociations"), "error");
      return;
    }
    if (dataCenterActionId.value === dataCenter.id) return;
    if (!(await deps.confirmAction(tr("facility.dataCenterDeleteConfirm", { name: dataCenter.name })))) return;
    dataCenterActionId.value = dataCenter.id;
    try {
      try {
        await deps.request(`/data-centers/${dataCenter.id}/`, { method: "DELETE" });
      } catch (error) {
        setActionError(error, tr("facility.dataCenterDeleteFailed"));
        return;
      }
      const successMessage = tr("facility.dataCenterDeleted");
      setActionMessage(successMessage);
      try {
        if (!(await refreshLocationManagement())) throw new Error(tr("common.retryLater"));
      } catch {
        setActionMessage(`${successMessage}；${tr("common.refreshFailed")}，${tr("common.retry")}`, "error");
      }
    } finally {
      dataCenterActionId.value = null;
    }
  }

  function openRoomModal(room?: ServerRoom, dataCenterId?: number) {
    if (!deps.can("racks.manage")) return;
    editingRoom.value = room || null;
    roomFormErrors.value = {};
    roomForm.value = room
      ? {
          data_center: String(room.data_center),
          name: room.name,
          owner_name: room.owner_name || "",
          contact_phone: room.contact_phone || "",
          notes: room.notes || "",
          is_active: room.is_active,
        }
      : {
          data_center: dataCenterId ? String(dataCenterId) : "",
          name: "",
          owner_name: "",
          contact_phone: "",
          notes: "",
          is_active: true,
        };
    showRoomModal.value = true;
  }

  async function saveRoom() {
    if (!deps.can("racks.manage")) return;
    if (roomSaving.value) return;
    roomSaving.value = true;
    roomFormErrors.value = {};
    roomForm.value.data_center = roomForm.value.data_center.trim();
    roomForm.value.name = roomForm.value.name.trim();
    roomForm.value.owner_name = roomForm.value.owner_name.trim();
    roomForm.value.contact_phone = roomForm.value.contact_phone.trim();
    roomForm.value.notes = roomForm.value.notes.trim();
    try {
      const path = editingRoom.value
        ? `/server-rooms/${editingRoom.value.id}/`
        : "/server-rooms/";
      await deps.request(path, {
        method: editingRoom.value ? "PATCH" : "POST",
        headers: revisionHeaders(editingRoom.value),
        body: JSON.stringify(roomForm.value),
      });
      showRoomModal.value = false;
      setActionMessage(tr("facility.roomSaved"));
      try {
        if (!(await refreshLocationManagement())) throw new Error(tr("facility.resourceRefreshFailed"));
      } catch {
        setActionMessage(tr("facility.roomSavedRefreshFailed"), "error");
      }
    } catch (error) {
      roomFormErrors.value = extractFormErrors(error, [
        "data_center",
        "name",
        "owner_name",
        "contact_phone",
        "notes",
        "is_active",
      ]);
      setActionError(error, tr("facility.roomSaveFailed"));
    } finally {
      roomSaving.value = false;
    }
  }

  async function updateRoomStatus(room: ServerRoom, isActive: boolean) {
    if (!deps.can("racks.manage")) return;
    if (updatingRoomId.value === room.id || room.is_active === isActive) return;
    updatingRoomId.value = room.id;
    try {
      await deps.request(`/server-rooms/${room.id}/`, {
        method: "PATCH",
        headers: revisionHeaders(room),
        body: JSON.stringify({ is_active: isActive }),
      });
      const successMessage = isActive ? tr("facility.roomEnabled") : tr("facility.roomDisabled");
      setActionMessage(successMessage);
      try {
        if (!(await refreshLocationManagement())) throw new Error(tr("facility.resourceRefreshFailed"));
      } catch {
        setActionMessage(`${successMessage}；${tr("common.refreshFailed")}，${tr("common.retry")}`, "error");
      }
    } catch (error) {
      setActionError(error, tr("facility.roomStatusFailed"));
    } finally {
      updatingRoomId.value = null;
    }
  }

  async function deleteRoom(room: ServerRoom) {
    if (!deps.can("racks.manage")) return;
    if (room.racks_count || room.assets_count) {
      setActionMessage(tr("facility.roomHasAssociations"), "error");
      return;
    }
    if (!(await deps.confirmAction(tr("facility.roomDeleteConfirm", { name: room.name })))) return;
    try {
      await deps.request(`/server-rooms/${room.id}/`, { method: "DELETE" });
    } catch (error) {
      setActionError(error, tr("facility.roomDeleteFailed"));
      return;
    }
    const successMessage = tr("facility.roomDeleted");
    setActionMessage(successMessage);
    try {
      if (!(await refreshLocationManagement())) throw new Error(tr("common.retryLater"));
    } catch {
      setActionMessage(`${successMessage}；${tr("common.refreshFailed")}，${tr("common.retry")}`, "error");
    }
  }

  function changeLocationSearch() {
    if (deps.updateRouteQuery?.({ search: locationSearch.value.trim() || undefined })) return;
    void deps.reload();
  }

  function changeLocationType(value: string) {
    if (!(value === "" || value === "data-center" || value === "room")) return;
    locationType.value = value;
    if (deps.updateRouteQuery?.({ type: value || undefined })) return;
    void deps.reload();
  }

  function changeLocationStatus(value: string) {
    if (!(value === "" || value === "active" || value === "inactive")) return;
    locationStatus.value = value;
    if (deps.updateRouteQuery?.({ status: value || undefined })) return;
    void deps.reload();
  }

  function changeLocationDataCenter() {
    if (deps.updateRouteQuery?.({ data_center: locationDataCenter.value || undefined })) return;
    void deps.reload();
  }

  function resetLocationFilters() {
    locationSearch.value = "";
    locationType.value = "";
    locationStatus.value = "";
    locationDataCenter.value = "";
    if (deps.clearRouteQuery?.(["search", "type", "status", "data_center"])) return;
    void deps.reload();
  }

  return {
    dataCenters,
    serverRooms,
    facilitySummary,
    locationSearch,
    locationType,
    locationStatus,
    locationDataCenter,
    locationManagementLoading,
    locationManagementError,
    dataCenterActionId,
    updatingRoomId,
    showDataCenterModal,
    editingDataCenter,
    dataCenterForm,
    dataCenterSaving,
    dataCenterFormErrors,
    showRoomModal,
    editingRoom,
    roomForm,
    roomSaving,
    roomFormErrors,
    loadDataCenters,
    loadServerRooms,
    loadLocationManagement,
    refreshLocationManagement,
    retryLocationManagement: () => void deps.reload(),
    openDataCenterModal,
    saveDataCenter,
    updateDataCenterStatus,
    deleteDataCenter,
    openRoomModal,
    saveRoom,
    updateRoomStatus,
    deleteRoom,
    changeLocationSearch,
    changeLocationType,
    changeLocationStatus,
    changeLocationDataCenter,
    resetLocationFilters,
  };
}
