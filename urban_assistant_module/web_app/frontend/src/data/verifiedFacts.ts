// Phase 13. Every number shown on the Home, About and Projects pages comes from this file, and
// every line says which project file it was read from. Do not type a result into a page.
export const FACTS = {
  // Integrated_Heat_HPI_Image_Dataset_2026.csv (Landsat 8/9, June-August 2021-2025, median)
  cells: '41,524',
  areaKm2: '415.24',
  meanLst: '44.6',
  // Amman-Heat-Website engine, whole study area, +3 percentage points of tree cover:
  // mean change over the modified cells -0.371 C, 22.89 km2 modified
  treesDelta: '−0.37',
  treesAreaKm2: '22.9',
  // same engine, +20 points of roof reflectance: mean -0.364 C over 319.86 km2, 10.02 % of the
  // modified area gets warmer in the model
  roofsDelta: '−0.36',
  roofsAreaKm2: '319.9',
  // cross-validation of the same model (DATA_SOURCES.md / model metadata)
  modelMae: '0.96',
  // traffic_model/Sumo_Latest_Update/traffic_summary.json
  baseSpeed: '34.5',
  baseVehicles: '3,579',
  // traffic_summary_brt_priority.json, traffic_summary_closure.json
  brtBusSpeed: '38.4',
  brtCarSpeed: '33.2',
  closureSpeed: '4.8',
  runs: '8',
} as const;
