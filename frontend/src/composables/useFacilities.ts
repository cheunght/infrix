import { computed } from "vue";
import {
  createFacilityHelpers,
  type FacilitiesApi,
  type FacilitiesDeps,
} from "./facilities/shared";
import { useLocationDirectory } from "./facilities/useLocationDirectory";
import { useRackCatalog } from "./facilities/useRackCatalog";
import { useRackCrud } from "./facilities/useRackCrud";

export type { FacilitiesApi, FacilitiesDeps };

export function useFacilities(deps: FacilitiesDeps) {
  const helpers = createFacilityHelpers(deps);
  const directory = useLocationDirectory(deps, helpers);
  const catalog = useRackCatalog(deps, helpers, {
    serverRooms: directory.serverRooms,
    loadServerRooms: directory.loadServerRooms,
  });
  const rackCrud = useRackCrud(deps, helpers, {
    serverRooms: directory.serverRooms,
    racks: catalog.racks,
    selectedDataCenter: catalog.selectedDataCenter,
    selectedRoom: catalog.selectedRoom,
    selectedRack: catalog.selectedRack,
    focusedRackId: catalog.focusedRackId,
    loadRackView: catalog.loadRackView,
    refreshLocationManagement: directory.refreshLocationManagement,
    clearRackSelection: catalog.clearRackSelection,
  });

  function closeModals() {
    directory.showDataCenterModal.value = false;
    directory.showRoomModal.value = false;
    rackCrud.showRackModal.value = false;
  }

  const hasOpenGlobalModal = computed(() => Boolean(
    directory.showDataCenterModal.value || directory.showRoomModal.value,
  ));

  return {
    request: deps.request,
    ...directory,
    ...catalog,
    ...rackCrud,
    closeModals,
    hasOpenGlobalModal,
  };
}
