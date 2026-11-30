import { computed, ref, watch, type Ref } from "vue";
import { isAbortError } from "../../api";
import type { Rack, ServerRoom } from "../../types";
import { tr, type FacilitiesDeps, type FacilityHelpers } from "./shared";

export interface RackCatalogDeps {
  serverRooms: Ref<ServerRoom[]>;
  loadServerRooms: (version?: number) => Promise<boolean | undefined>;
}

export function useRackCatalog(
  deps: FacilitiesDeps,
  helpers: FacilityHelpers,
  directory: RackCatalogDeps,
) {
  const { requestErrorMessage, loadAllPages } = helpers;
  const { serverRooms, loadServerRooms } = directory;

  const racks = ref<Rack[]>([]);
  const locatedRack = ref<Rack | null>(null);
  const rackListLoading = ref(false);
  const rackCanvasLoading = ref(false);
  const rackListError = ref("");
  const rackCanvasError = ref("");
  const rackViewRequestId = ref(0);
  // Rack View filter ids stay numeric internally.  Route/query values are
  // converted at the App boundary before they reach these refs.
  const selectedDataCenter = ref<number | null>(null);
  const selectedRoom = ref<number | null>(null);
  const selectedRack = ref("");
  const selectedRackDeviceTypeId = ref("");
  const focusedRackId = ref<number | null>(null);
  const rackCount = ref(0);
  const rackPage = ref(1);
  const rackPageSize = ref(8);

  let pendingRackLocate: { assetId: number; rackId: number } | null = null;

  function focusRackDetail(rack: Rack | null) {
    locatedRack.value = rack;
    if (rack) {
      racks.value = racks.value.map((row) => (row.id === rack.id ? rack : row));
      focusedRackId.value = rack.id;
    }
  }

  function schedulePendingRackLocate(assetId: number, rackId: number) {
    pendingRackLocate = { assetId, rackId };
  }

  function clearPendingRackLocate() {
    pendingRackLocate = null;
  }

  function consumePendingRackLocate() {
    if (!pendingRackLocate || deps.page.value !== "racks") return;
    const target = pendingRackLocate;
    const matched = visibleRacks.value.some((rack) =>
      rack.id === target.rackId &&
      rack.allocations.some((allocation) => allocation.asset === target.assetId),
    );
    if (!matched) return;
    pendingRackLocate = null;
    void deps.openRackAssetDetail(target.assetId, target.rackId);
  }

  // Asset forms still need the active room/rack relations. Keep this focused
  // auxiliary loader separate from the locations page so opening an asset form
  // does not couple it to the locations tree's presentation filters.
  async function loadRackManagement(version = deps.beginLoad()): Promise<boolean> {
    if (!deps.can("racks.view")) return false;
    const [roomsResult, racksResult] = await Promise.allSettled([
      loadServerRooms(version),
      loadAllPages<Rack>("/racks/?page_size=50&is_active=true", version),
    ]);
    if (!deps.isCurrentLoad(version)) return true;
    if (roomsResult.status === "rejected" && !isAbortError(roomsResult.reason)) {
      throw roomsResult.reason;
    }
    if (racksResult.status === "rejected") {
      if (isAbortError(racksResult.reason)) return false;
      throw racksResult.reason;
    }
    racks.value = racksResult.value || [];
    return true;
  }

  function rackListPath(pageNumber: number) {
    const params = new URLSearchParams({
      page: String(pageNumber),
      page_size: String(rackPageSize.value),
    });
    if (selectedDataCenter.value !== null) params.set("room__data_center", String(selectedDataCenter.value));
    if (selectedRoom.value !== null) params.set("room", String(selectedRoom.value));
    if (selectedRack.value) params.set("search", selectedRack.value);
    if (selectedRackDeviceTypeId.value) params.set("device_type", selectedRackDeviceTypeId.value);
    return `/racks/?${params.toString()}`;
  }

  async function requestRackPage(pageNumber: number) {
    const result = await deps.request<{ results?: Rack[]; count?: number } | Rack[]>(
      rackListPath(pageNumber),
    );
    return {
      rows: Array.isArray(result) ? result : result?.results || [],
      count: Array.isArray(result) ? result.length : Number(result?.count || 0),
    };
  }

  async function loadRackView(version = deps.beginLoad()) {
    if (!deps.can("racks.view")) return false;
    const requestId = ++rackViewRequestId.value;
    const requestedFocusedRackId = focusedRackId.value;
    if (deps.isCurrentLoad(version)) {
      rackListLoading.value = true;
      rackCanvasLoading.value = true;
      rackListError.value = "";
      rackCanvasError.value = "";
      racks.value = [];
      rackCount.value = 0;
      clearRackSelection();
    }
    try {
      if (selectedRoom.value) {
        try {
          const selectedRoomDetail = await deps.request<ServerRoom>(`/server-rooms/${selectedRoom.value}/`);
          if (!selectedRoomDetail.is_active) selectedRoom.value = null;
        } catch (error) {
          if (!isAbortError(error)) selectedRoom.value = null;
        }
        if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
      }
      const result = await requestRackPage(rackPage.value);
      if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
      racks.value = result.rows;
      rackCount.value = result.count;
      const lastPage = Math.max(1, Math.ceil(rackCount.value / rackPageSize.value));
      if (rackPage.value > lastPage) {
        rackPage.value = lastPage;
        return loadRackView(version);
      }
      if (requestedFocusedRackId && !racks.value.some((rack) => rack.id === requestedFocusedRackId)) {
        try {
          const target = await deps.request<Rack>(`/racks/${requestedFocusedRackId}/`);
          if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
          let centerMatches = true;
          if (selectedDataCenter.value !== null) {
            const room = serverRooms.value.find((room) => room.id === target.room)
              || await deps.request<ServerRoom>(`/server-rooms/${target.room}/`);
            centerMatches = room.data_center === selectedDataCenter.value;
          }
          if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
          locatedRack.value = centerMatches && (selectedRoom.value === null || target.room === selectedRoom.value) ? target : null;
        } catch (error) {
          if (isAbortError(error) || !deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
          locatedRack.value = null;
        }
      }
      if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
      focusedRackId.value = visibleRacks.value.find((rack) => rack.id === requestedFocusedRackId)?.id
        || racks.value[0]?.id
        || null;
      consumePendingRackLocate();
      return true;
    } catch (error) {
      if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value || isAbortError(error)) return;
      const message = requestErrorMessage(error, tr("facility.rackLoadFailed"));
      rackListError.value = message;
      rackCanvasError.value = message;
      return false;
    } finally {
      if (deps.isCurrentLoad(version) && requestId === rackViewRequestId.value) {
        rackListLoading.value = false;
        rackCanvasLoading.value = false;
      }
    }
  }

  async function loadRackPage(pageNumber: number) {
    if (!deps.can("racks.view")) return;
    const nextPage = Math.min(
      Math.max(pageNumber, 1),
      Math.max(1, Math.ceil(rackCount.value / rackPageSize.value)),
    );
    if (nextPage === rackPage.value) return;

    clearRackSelection();
    rackPage.value = nextPage;
    const version = deps.beginLoad();
    const requestId = ++rackViewRequestId.value;
    rackListLoading.value = true;
    rackListError.value = "";
    let pageToLoad = nextPage;

    try {
      while (true) {
        const result = await requestRackPage(pageToLoad);
        if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value) return;
        const lastPage = Math.max(1, Math.ceil(result.count / rackPageSize.value));
        if (pageToLoad > lastPage) {
          pageToLoad = lastPage;
          rackPage.value = pageToLoad;
          continue;
        }
        rackPage.value = pageToLoad;
        racks.value = result.rows;
        rackCount.value = result.count;
        return;
      }
    } catch (error) {
      if (!deps.isCurrentLoad(version) || requestId !== rackViewRequestId.value || isAbortError(error)) return;
      rackListError.value = requestErrorMessage(error, tr("facility.rackLoadFailed"));
    } finally {
      if (deps.isCurrentLoad(version) && requestId === rackViewRequestId.value) {
        rackListLoading.value = false;
      }
    }
  }

  function retryRackView() {
    void deps.reload();
  }

  const visibleRacks = computed(() =>
    [...(locatedRack.value && !racks.value.some((rack) => rack.id === locatedRack.value?.id) ? [locatedRack.value] : []), ...racks.value].filter(
      (rack) =>
        selectedRoom.value === null || String(rack.room) === String(selectedRoom.value),
    ),
  );
  const roomOptions = computed(() =>
    serverRooms.value
      .filter(
        (room) =>
          room.is_active &&
          (!selectedDataCenter.value || String(room.data_center) === String(selectedDataCenter.value)),
      )
      .map((room) => ({ id: room.id, name: room.name, data_center_name: room.data_center_name })),
  );
  const hasRackFilters = computed(() => Boolean(
    selectedDataCenter.value !== null || selectedRoom.value !== null || selectedRack.value || selectedRackDeviceTypeId.value,
  ));
  const focusedRack = computed(
    () =>
      visibleRacks.value.find((rack) => rack.id === focusedRackId.value) ||
      visibleRacks.value[0] ||
      null,
  );
  const rackDetailOpen = computed(
    () => deps.page.value === "racks" && deps.showAssetDetail.value,
  );
  const displayedRacks = computed(() =>
    focusedRack.value ? [focusedRack.value] : [],
  );

  watch(
    visibleRacks,
    (currentRacks) => {
      if (!currentRacks.some((rack) => rack.id === focusedRackId.value)) {
        focusedRackId.value = currentRacks[0]?.id ?? null;
      }
      consumePendingRackLocate();
      if (
        deps.page.value === "racks" &&
        deps.detailAsset.value?.id &&
        !currentRacks.some((rack) =>
          rack.allocations.some(
            (allocation) => allocation.asset === deps.detailAsset.value?.id,
          ),
        )
      ) {
        deps.closeAssetDetail();
      }
    },
    { immediate: true },
  );

  function rackUnitHeight(_rack: Rack) {
    return deps.viewportHeight.value < 720 ? 18 : 20;
  }
  function rackBodyStyle(rack: Rack) {
    const unitHeight = rackUnitHeight(rack);
    return {
      height: `${rack.total_u * unitHeight}px`,
      "--rack-total-u": String(rack.total_u),
      "--rack-u-height": `${unitHeight}px`,
    };
  }
  function rackAllocationStyle(rack: Rack, allocation: Rack["allocations"][number]) {
    return {
      "grid-row": `${rack.total_u - allocation.end_u + 1} / span ${allocation.units}`,
      "--rack-device-color": allocation.device_type_color || "#64748b",
    };
  }
  function activeOccupiedRanges(rack: Rack) {
    const activeReservations = (rack.reservations || []).filter(
      (reservation) => !reservation.status || reservation.status === "active",
    );
    return [...rack.allocations, ...activeReservations].sort(
      (a, b) => a.start_u - b.start_u || a.end_u - b.end_u,
    );
  }
  function rackUsedU(rack: Rack) {
    if (rack.used_u != null) return rack.used_u;
    const allocations = activeOccupiedRanges(rack);
    const occupied = allocations.reduce((sum, allocation) => sum + allocation.units, 0);
    const singleUnitGaps = allocations.slice(1).reduce((sum, allocation, index) => {
      const previous = allocations[index];
      return sum + (allocation.start_u - previous.end_u - 1 === 1 ? 1 : 0);
    }, 0);
    return Math.min(rack.total_u, occupied + singleUnitGaps);
  }
  function rackGapUnavailable(rack: Rack, u: number) {
    const allocations = activeOccupiedRanges(rack);
    return allocations.slice(1).some((allocation, index) => {
      const previous = allocations[index];
      return allocation.start_u - previous.end_u - 1 === 1 && previous.end_u + 1 === u;
    });
  }
  function rackUtilization(rack: Rack) {
    return rack.total_u > 0 ? Math.round((rackUsedU(rack) / rack.total_u) * 100) : 0;
  }
  function rackUtilizationColor(rack: Rack) {
    const utilization = rackUtilization(rack);
    return utilization >= 90 ? "#DC2626" : utilization >= 80 ? "#D97706" : "#2864EB";
  }
  function focusRack(rack: Rack) {
    focusedRackId.value = rack.id;
    window.requestAnimationFrame(() => {
      document.getElementById(`rack-view-${rack.id}`)?.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
        inline: "center",
      });
    });
  }
  function selectRack(rack: Rack) {
    if (focusedRackId.value !== rack.id) deps.updateRouteQuery?.({ rack: String(rack.id), rack_asset: undefined });
    if (rackDetailOpen.value && focusedRackId.value !== rack.id) deps.closeAssetDetail();
    focusRack(rack);
  }
  function clearRackSelection() {
    focusedRackId.value = null;
    deps.closeAssetDetail();
  }
  function changeDataCenter() {
    if (selectedRoom.value !== null) {
      const room = serverRooms.value.find((item) => String(item.id) === String(selectedRoom.value));
      const roomBelongsToSelectedCenter = Boolean(
        room && (
          selectedDataCenter.value === null
          || String(room.data_center) === String(selectedDataCenter.value)
        ),
      );
      if (!roomBelongsToSelectedCenter) selectedRoom.value = null;
    }
    selectedRack.value = "";
    selectedRackDeviceTypeId.value = "";
    clearRackSelection();
    rackPage.value = 1;
    if (deps.updateRouteQuery?.({
      rack_asset: undefined,
      data_center: selectedDataCenter.value === null ? undefined : String(selectedDataCenter.value),
      room: selectedRoom.value === null ? undefined : String(selectedRoom.value),
      rack: undefined,
      rack_code: undefined,
      device_type: undefined,
    })) return;
    void deps.reload();
  }
  function changeRoomFilter() {
    clearRackSelection();
    rackPage.value = 1;
    if (deps.updateRouteQuery?.({
      rack_asset: undefined,
      data_center: selectedDataCenter.value === null ? undefined : String(selectedDataCenter.value),
      room: selectedRoom.value === null ? undefined : String(selectedRoom.value),
      rack: undefined,
      rack_code: undefined,
      device_type: undefined,
    })) return;
    void deps.reload();
  }
  function changeRackFilter() {
    clearRackSelection();
    rackPage.value = 1;
    if (deps.updateRouteQuery?.({
      rack_asset: undefined,
      data_center: selectedDataCenter.value === null ? undefined : String(selectedDataCenter.value),
      room: selectedRoom.value === null ? undefined : String(selectedRoom.value),
      rack: undefined,
      rack_code: selectedRack.value.trim() || undefined,
      device_type: selectedRackDeviceTypeId.value || undefined,
    })) return;
    void deps.reload();
  }
  function resetRackFilters() {
    selectedDataCenter.value = null;
    selectedRoom.value = null;
    selectedRack.value = "";
    selectedRackDeviceTypeId.value = "";
    clearRackSelection();
    rackPage.value = 1;
    if (deps.clearRouteQuery?.(["data_center", "room", "rack", "rack_code", "device_type", "rack_asset"])) return;
    void deps.reload();
  }
  function changeRackPage(pageNumber: number) {
    const nextPage = Math.min(Math.max(pageNumber, 1), Math.max(1, Math.ceil(rackCount.value / rackPageSize.value)));
    if (nextPage === rackPage.value) return;
    void loadRackPage(nextPage);
  }

  return {
    racks,
    rackListLoading,
    rackCanvasLoading,
    rackListError,
    rackCanvasError,
    selectedDataCenter,
    selectedRoom,
    selectedRack,
    selectedRackDeviceTypeId,
    focusedRackId,
    rackCount,
    rackPage,
    rackPageSize,
    loadRackManagement,
    loadRackView,
    focusRackDetail,
    schedulePendingRackLocate,
    clearPendingRackLocate,
    consumePendingRackLocate,
    visibleRacks,
    roomOptions,
    hasRackFilters,
    focusedRack,
    rackDetailOpen,
    displayedRacks,
    rackBodyStyle,
    rackAllocationStyle,
    rackUsedU,
    rackGapUnavailable,
    rackUtilization,
    rackUtilizationColor,
    selectRack,
    clearRackSelection,
    retryRackView,
    changeDataCenter,
    changeRoomFilter,
    changeRackFilter,
    resetRackFilters,
    changeRackPage,
  };
}
