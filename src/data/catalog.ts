/**
 * Hard-coded catalog (contract §5.6), owned by WS-H.
 *
 * One functional project (Kotli Sattian, with the real captured plot FR-01) and three British Columbia
 * demo projects. Blocks and plots are generated deterministically (src/data/generate.ts).
 * Real plots: `dataPath` points at public/data/plots/<id>/ and `summary` mirrors that plot's plot.json
 * so aggregation stays synchronous.
 */
import type {LonLat, PlotSummary, Project} from '@/types';
import {type BlockSpec, makeBlock, PROFILES, type StandProfile} from './generate';

/** From testdata/fariy_1_test/plot_summary.json (carbon = 0.5 × biomass, CO2e = 3.667 × carbon). */
export const FARIY_1_TEST_SUMMARY: PlotSummary = {
  plotAreaM2: 452.34,
  nInstances: 40,
  nValidTrees: 29,
  nRejected: 11,
  stemsPerHa: 641.1,
  dbhCmMean: 30.13,
  dbhCmMedian: 28.87,
  dbhCmMin: 18.47,
  dbhCmMax: 42.24,
  quadraticMeanDbhCm: 31.04,
  heightMMean: 5.35,
  heightMMax: 7.46,
  basalAreaM2: 2.195,
  basalAreaM2PerHa: 48.53,
  woodVolumeM3: 6.013,
  woodVolumeM3PerHa: 132.93,
  biomassT: 3.006,
  biomassTPerHa: 66.46,
  carbonT: 1.503,
  co2eT: 5.512,
  nSpacingConflictTrees: 23,
  nThinningRemove: 12,
};

/** From testdata/map_fused_cropped_r20_ff3d/plot_summary.json (exported as fairy_2). */
export const FAIRY_2_SUMMARY: PlotSummary = {
  plotAreaM2: 1623.25,
  nInstances: 191,
  nValidTrees: 154,
  nRejected: 37,
  stemsPerHa: 948.7,
  dbhCmMean: 19.75,
  dbhCmMedian: 18.41,
  dbhCmMin: 8.22,
  dbhCmMax: 72.34,
  quadraticMeanDbhCm: 21.43,
  heightMMean: 8.19,
  heightMMax: 22.99,
  basalAreaM2: 3.608,
  basalAreaM2PerHa: 22.23,
  woodVolumeM3: 19.464,
  woodVolumeM3PerHa: 119.91,
  biomassT: 9.732,
  biomassTPerHa: 59.95,
  carbonT: 4.866,
  co2eT: 17.843,
  nSpacingConflictTrees: 122,
  nThinningRemove: 69,
};

/** From PipelineRunner outputs/20261120_090713 (plot.json summary). */
export const PLOT_20261120_090713_SUMMARY: PlotSummary = {
  plotAreaM2: 1631.41,
  nInstances: 161,
  nValidTrees: 58,
  nRejected: 103,
  stemsPerHa: 355.52,
  dbhCmMean: 43.25,
  dbhCmMedian: 43.42,
  dbhCmMin: 7.79,
  dbhCmMax: 124.53,
  quadraticMeanDbhCm: 49.84,
  heightMMean: 18.5,
  heightMMax: 33.96,
  basalAreaM2: 3.707,
  basalAreaM2PerHa: 22.73,
  woodVolumeM3: 63.545,
  woodVolumeM3PerHa: 389.51,
  biomassT: 31.772,
  biomassTPerHa: 194.75,
  carbonT: 15.886,
  co2eT: 58.255,
  nSpacingConflictTrees: 33,
  nThinningRemove: 17,
};

/** From ForestToolkit outputs/20261124_090800 (plot.json summary). Tree + stem refinement off (QC'd instances). */
export const PLOT_20261124_090800_SUMMARY: PlotSummary = {
  plotAreaM2: 376.11,
  nInstances: 52,
  nValidTrees: 45,
  nRejected: 7,
  stemsPerHa: 1196.46,
  dbhCmMean: 25.55,
  dbhCmMedian: 25.44,
  dbhCmMin: 12.3,
  dbhCmMax: 38.12,
  quadraticMeanDbhCm: 26.52,
  heightMMean: 19.42,
  heightMMax: 28.11,
  basalAreaM2: 1.326,
  basalAreaM2PerHa: 35.26,
  woodVolumeM3: 16.136,
  woodVolumeM3PerHa: 429.01,
  biomassT: 8.068,
  biomassTPerHa: 214.51,
  carbonT: 4.034,
  co2eT: 14.792,
  nSpacingConflictTrees: 38,
  nThinningRemove: 20,
};

/**
 * From public/data/plots/pnw_l3_p01/plot.json — the first **ULS (drone LiDAR)** plot in the app:
 * a 50 × 50 m patch cut out of the Zenmuse L3 cloud0 capture (tools/prepare_plot_uls.py).
 * Unlike the backpack plots, biomass here is derived from stem volume × 450 kg/m³, and the spacing
 * counts come from nearest-neighbour distance, not from the pipeline (see plot.json → `derived`).
 */
export const PNW_L3_P01_SUMMARY: PlotSummary = {
  plotAreaM2: 2500,
  nInstances: 114,
  nValidTrees: 106,
  nRejected: 8,
  stemsPerHa: 424,
  dbhCmMean: 31.98,
  dbhCmMedian: 31.68,
  dbhCmMin: 13.43,
  dbhCmMax: 42.88,
  quadraticMeanDbhCm: 32.51,
  heightMMean: 21.89,
  heightMMax: 27.59,
  basalAreaM2: 7.969,
  basalAreaM2PerHa: 31.87,
  woodVolumeM3: 96.804,
  woodVolumeM3PerHa: 387.21,
  biomassT: 43.562,
  biomassTPerHa: 174.25,
  carbonT: 21.781,
  co2eT: 79.87,
  nSpacingConflictTrees: 100,
  nThinningRemove: 45,
};

/** Plot 20261120_090713 location — approximate (Okanagan, BC) until the GPS fix is available. */
const P20261120: LonLat = [-119.2489, 49.8612];
/** Plot 20261124_090800 location — approximate, ~240 m SW of 20261120_090713 in the same block. */
const P20261124: LonLat = [-119.25112, 49.85946];

/** Plot FR-01 location (plot.json geo) — approximate until the GPS fix is confirmed. */
const FR01: LonLat = [73.5237, 33.8086];
/** Plot FR-02 location — approximate (no GPS fix yet), ~55 m NE of FR-01. */
const FR02: LonLat = [73.5242, 33.8089];

function blocks(
  seed: number,
  center: LonLat,
  specs: BlockSpec[],
  profile: StandProfile,
  opts: {spacingM: number; captureMonth: string},
) {
  return specs.map((s, i) =>
    makeBlock(seed + i * 101, center, s, profile, {...opts, plotPrefix: s.id.toUpperCase().replace(/^[A-Z]+-/, '')}),
  );
}

// ── Kotli Sattian (functional) ──────────────────────────────────────────────
const KS_BLOCKS: BlockSpec[] = [
  {
    id: 'ks-b01',
    name: 'KS-B01 Fairy Ridge',
    status: 'in_progress',
    areaHa: 4.2,
    at: [0, 0],
    extraPlots: [
      {
        id: 'fariy_1_test',
        name: 'Plot FR-01',
        center: FR01,
        status: 'processed',
        captureDate: '2026-09-30T16:28:35+05:00',
        dataPath: '/data/plots/fariy_1_test',
        summary: FARIY_1_TEST_SUMMARY,
      },
      {
        id: 'fairy_2',
        name: 'Plot FR-02',
        center: FR02,
        status: 'processed',
        captureDate: '2026-09-30T15:52:24+05:00',
        dataPath: '/data/plots/fairy_2',
        summary: FAIRY_2_SUMMARY,
      },
      {
        // Same capture as FR-01, subsampled to 300k points for fast loading. No summary, so it
        // doesn't double-count FR-01 in block / project statistics.
        id: 'sample',
        name: 'Plot FR-01 · quick preview',
        center: [FR01[0] - 0.0004, FR01[1] + 0.0003],
        status: 'captured',
        captureDate: '2026-09-30T16:28:35+05:00',
        dataPath: '/data/plots/sample',
      },
    ],
  },
  {id: 'ks-b02', name: 'KS-B02 Chattar Slope', status: 'cruised', areaHa: 6.8, at: [520, 380]},
  {id: 'ks-b03', name: 'KS-B03 Nara Nullah', status: 'cruised', areaHa: 3.9, at: [-610, 240]},
  {id: 'ks-b04', name: 'KS-B04 Patriata Spur', status: 'in_progress', areaHa: 5.5, at: [180, -720]},
  {id: 'ks-b05', name: 'KS-B05 Banda Hill', status: 'pending', areaHa: 7.4, at: [-480, -560]},
  {id: 'ks-b06', name: 'KS-B06 Kohala Bend', status: 'pending', areaHa: 4.6, at: [980, -180]},
  {id: 'ks-b07', name: 'KS-B07 Upper Karor', status: 'cruised', areaHa: 3.1, at: [-160, 820]},
];

// ── British Columbia demo projects ──────────────────────────────────────────
// Centres picked on forested ground with harvest cutblocks (checked against Esri imagery).
const OKANAGAN: LonLat = [-119.25, 49.86];
const CARIBOO: LonLat = [-122.35, 52.18];
const KOOTENAY: LonLat = [-117.35, 49.45];

// ── Columbia Gorge (functional, drone / ULS) ────────────────────────────────
/** Centre of the Zenmuse L3 cloud0 footprint, UTM 10N → WGS84 (near Mosier, Oregon). */
const COLUMBIA_GORGE: LonLat = [-121.4700074, 45.5520449];
/** Plot CG-01 centre — a real GPS fix, straight from the patch's plot.json. */
const CG01: LonLat = [-121.4688223, 45.5546394];

/**
 * The capture is one 31.7 ha drone cloud (cloud0), so CG-B01 carries its real footprint and the
 * processed plot cut from it; the neighbouring blocks are demo stand-ins like the BC projects'.
 */
const CG_BLOCKS: BlockSpec[] = [
  {
    id: 'cg-b01',
    name: 'CG-B01 Mosier Creek',
    status: 'in_progress',
    areaHa: 31.7,
    // 87 m east / 290 m north of the footprint centre, so the block's outline sits on the patch
    // that was actually processed (Plot CG-01) instead of beside it.
    at: [87, 290],
    extraPlots: [
      {
        id: 'pnw_l3_p01',
        name: 'Plot CG-01',
        center: CG01,
        status: 'processed',
        captureDate: '2026-12-14T13:18:50-08:00',
        dataPath: '/data/plots/pnw_l3_p01',
        summary: PNW_L3_P01_SUMMARY,
      },
    ],
  },
  {id: 'cg-b02', name: 'CG-B02 Rowena Bench', status: 'cruised', areaHa: 18.4, at: [1100, 600]},
  {id: 'cg-b03', name: 'CG-B03 Seven Mile Hill', status: 'in_progress', areaHa: 24.1, at: [-1400, 900]},
  {id: 'cg-b04', name: 'CG-B04 Dry Hollow', status: 'pending', areaHa: 12.8, at: [700, -1600]},
  {id: 'cg-b05', name: 'CG-B05 Chenoweth Ridge', status: 'pending', areaHa: 20.5, at: [-1900, -800]},
];

const blk = (id: string, status: BlockSpec['status'], areaHa: number, at: [number, number]): BlockSpec => ({
  id: id.toLowerCase().replace(/\//g, '-'),
  name: id,
  status,
  areaHa,
  at,
});

export const catalog: Project[] = [
  {
    id: 'kotli-sattian',
    name: 'Kotli Sattian Pine Cruise',
    client: 'Punjab Forest Department',
    region: 'Murree Hills, Punjab',
    country: 'Pakistan',
    status: 'active',
    center: FR01,
    areaHa: KS_BLOCKS.reduce((a, b) => a + b.areaHa, 0),
    lastCapture: '2026-09-30',
    species: ['Chir pine'],
    targets: {sph: 600, minDbhCm: 15},
    blocks: blocks(7001, FR01, KS_BLOCKS, PROFILES.chirPine, {spacingM: 50, captureMonth: '2026-09'}),
  },
  {
    // The only drone (ULS) project: captured with a Zenmuse L3 instead of the backpack rig, so its
    // plots have real LiDAR colour but no walked path, no rig video and no species attribution.
    id: 'pnw-columbia-gorge',
    name: 'Columbia Gorge Drone Cruise',
    client: 'Farmevo R&D',
    region: 'Columbia River Gorge, Oregon',
    country: 'United States',
    status: 'active',
    center: COLUMBIA_GORGE,
    areaHa: 0,
    lastCapture: '2026-12-14',
    species: ['Unclassified'],
    targets: {sph: 600, minDbhCm: 12.5},
    blocks: blocks(9001, COLUMBIA_GORGE, CG_BLOCKS, PROFILES.douglasFir, {
      spacingM: 100,
      captureMonth: '2026-12',
    }),
  },
  {
    id: 'bc-okanagan',
    name: 'Okanagan Highlands Restock Survey',
    client: 'Okanagan Timber Co.',
    region: 'Southern Interior, BC',
    country: 'Canada',
    status: 'active',
    center: OKANAGAN,
    areaHa: 0,
    lastCapture: '2026-11-24',
    species: ['Douglas-fir', 'Lodgepole pine'],
    targets: {sph: 1200, minDbhCm: 7.5},
    blocks: blocks(
      8101,
      OKANAGAN,
      [
        {
          ...blk('A18667/216/LV4357', 'cruised', 12.6, [0, 0]),
          extraPlots: [
            {
              id: '20261120_090713',
              name: 'Plot 2026-11-20 09:07',
              center: P20261120,
              status: 'processed',
              captureDate: '2026-11-20T09:07:13-08:00',
              dataPath: '/data/plots/20261120_090713',
              summary: PLOT_20261120_090713_SUMMARY,
            },
            {
              id: '20261124_090800',
              name: 'Plot 2026-11-24 09:08',
              center: P20261124,
              status: 'processed',
              captureDate: '2026-11-24T09:08:00-08:00',
              dataPath: '/data/plots/20261124_090800',
              summary: PLOT_20261124_090800_SUMMARY,
            },
          ],
        },
        blk('A18667/541/LV4386', 'cruised', 9.4, [1500, 700]),
        blk('A18667/217/LV4357', 'in_progress', 8.1, [-900, -650]),
        blk('A18670/102/LV4401', 'in_progress', 15.2, [2600, -1100]),
        blk('A18670/118/LV4401', 'pending', 6.3, [-2200, 1300]),
        blk('A18671/009/LV4412', 'pending', 11.0, [700, 2400]),
      ],
      PROFILES.douglasFir,
      {spacingM: 100, captureMonth: '2026-08'},
    ),
  },
  {
    id: 'bc-cariboo',
    name: 'Cariboo Post-Fire Stocking Survey',
    client: 'Williams Lake Community Forest',
    region: 'Cariboo, BC',
    country: 'Canada',
    status: 'completed',
    center: CARIBOO,
    areaHa: 0,
    lastCapture: '2026-07-14',
    species: ['Lodgepole pine', 'Interior spruce'],
    targets: {sph: 1400, minDbhCm: 7.5},
    blocks: blocks(
      8202,
      CARIBOO,
      [
        blk('WL-2021-F14', 'cruised', 18.4, [0, 0]),
        blk('WL-2021-F15', 'cruised', 10.2, [2100, 900]),
        blk('WL-2021-F17', 'cruised', 7.7, [-1600, 1400]),
        blk('WL-2021-F22', 'cruised', 13.9, [900, -1900]),
      ],
      PROFILES.lodgepole,
      {spacingM: 100, captureMonth: '2026-07'},
    ),
  },
  {
    id: 'bc-kootenay',
    name: 'Kootenay Lake Selective Harvest Cruise',
    client: 'Kootenay Lake Forest Products',
    region: 'Kootenay, BC',
    country: 'Canada',
    status: 'planned',
    center: KOOTENAY,
    areaHa: 0,
    species: ['Western redcedar', 'Douglas-fir', 'Spruce'],
    targets: {sph: 900, minDbhCm: 12.5},
    blocks: blocks(
      8303,
      KOOTENAY,
      [
        blk('KL-H301', 'in_progress', 9.8, [0, 0]),
        blk('KL-H302', 'pending', 12.1, [1300, 1100]),
        blk('KL-H305', 'pending', 7.2, [-1500, -500]),
        blk('KL-H309', 'pending', 14.6, [400, -2000]),
        blk('KL-H311', 'pending', 5.4, [-700, 1900]),
      ],
      PROFILES.spruceFir,
      {spacingM: 100, captureMonth: '2026-10'},
    ),
  },
];

// Project area = sum of block areas.
for (const p of catalog) p.areaHa = Math.round(p.blocks.reduce((a, b) => a + b.areaHa, 0) * 10) / 10;
