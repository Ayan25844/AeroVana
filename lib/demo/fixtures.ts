import type {
  BoundingBox,
  Capability,
  Environment,
  EntityRelationship,
  EntityVisibility,
  OcclusionLevel,
  SceneConfig,
  SceneEntity,
  ValidationCheck,
  ValidationReport,
  ValidationStatus,
  VisualQuestion,
  VisualTask,
} from '@/lib/types'
import {
  CAMERA_LABELS,
  ENVIRONMENT_LABELS,
  FLOOD_SEVERITY_LABELS,
  WEATHER_LABELS,
} from '@/lib/labels'

/*
 * Demo scenes. Bounding boxes are pixel coordinates measured against the
 * 1408 × 768 images in public/demo/scenes, so overlays line up with real objects.
 */

export const DEMO_IMAGE_WIDTH = 1408
export const DEMO_IMAGE_HEIGHT = 768

export type FixtureQuestion = Omit<VisualQuestion, 'validation_status'>

export interface SceneFixture {
  environment: Environment
  imageUrl: string
  entities: SceneEntity[]
  questions: FixtureQuestion[]
}

function box(x: number, y: number, width: number, height: number): BoundingBox {
  return { x, y, width, height }
}

function entity(
  id: string,
  objectClass: string,
  bounding_box: BoundingBox,
  visibility: EntityVisibility = 'visible',
  occlusion: OcclusionLevel = 'none',
  relationships: EntityRelationship[] = [],
): SceneEntity {
  return { id, object_class: objectClass, bounding_box, visibility, occlusion, relationships }
}

function question(
  id: string,
  text: string,
  capability: Capability,
  reference_answer: string,
  evidence_entity_ids: string[],
  answer_type: FixtureQuestion['answer_type'],
  scoring_method: FixtureQuestion['scoring_method'],
): FixtureQuestion {
  return { id, question: text, capability, reference_answer, evidence_entity_ids, answer_type, scoring_method }
}

const RURAL_VILLAGE: SceneFixture = {
  environment: 'rural_village',
  imageUrl: '/demo/scenes/scene-rural-village.png',
  entities: [
    entity('E-001', 'rescue_boat', box(292, 596, 56, 24), 'visible', 'none'),
    entity('E-002', 'rescue_boat', box(548, 484, 38, 20), 'visible', 'none'),
    entity('E-003', 'rescue_boat', box(58, 712, 62, 28), 'visible', 'none'),
    entity('E-004', 'rescue_boat', box(636, 402, 26, 16), 'visible', 'none'),
    entity('E-005', 'vehicle_car', box(105, 592, 36, 24), 'partially_visible', 'partial'),
    entity('E-006', 'house_red_roof', box(455, 362, 112, 84), 'visible', 'none', [
      { type: 'adjacent_to', target_id: 'E-007' },
    ]),
    entity('E-007', 'house_red_roof', box(800, 440, 130, 96), 'visible', 'none', [
      { type: 'adjacent_to', target_id: 'E-006' },
    ]),
    entity('E-008', 'vehicle_car', box(300, 540, 26, 20), 'submerged', 'partial'),
    entity('E-009', 'hedgerow', box(350, 455, 380, 313), 'visible', 'none'),
  ],
  questions: [
    question(
      'Q-01',
      'How many boats are visible on the floodwater in this scene?',
      'object_counting',
      '4',
      ['E-001', 'E-002', 'E-003', 'E-004'],
      'count',
      'exact_match',
    ),
    question(
      'Q-02',
      'Is the boat nearest the bottom-left corner (E-003) positioned below the central red-roof house (E-006)?',
      'spatial_reasoning',
      'Yes',
      ['E-003', 'E-006'],
      'boolean',
      'exact_match',
    ),
    question(
      'Q-03',
      'Are any vehicles partly hidden by floodwater or vegetation?',
      'occlusion_visibility',
      'Yes, E-005 and E-008 are partly hidden',
      ['E-005', 'E-008'],
      'categorical',
      'set_match',
    ),
    question(
      'Q-04',
      'Which linear feature most obstructs direct boat passage across the centre of the scene?',
      'obstacle_identification',
      'Hedgerow (E-009)',
      ['E-009'],
      'categorical',
      'normalized_text',
    ),
    question(
      'Q-05',
      'Are there more boats than submerged or partly hidden vehicles?',
      'cross_object_reasoning',
      'Yes',
      ['E-001', 'E-002', 'E-003', 'E-004', 'E-005', 'E-008'],
      'boolean',
      'exact_match',
    ),
  ],
}

const URBAN_SETTLEMENT: SceneFixture = {
  environment: 'urban_settlement',
  imageUrl: '/demo/scenes/scene-urban-settlement.png',
  entities: [
    entity('E-001', 'rescue_boat', box(645, 560, 62, 32), 'visible', 'none'),
    entity('E-002', 'rescue_boat', box(940, 588, 68, 24), 'visible', 'none'),
    entity('E-003', 'van_white', box(252, 636, 66, 29), 'visible', 'none', [
      { type: 'left_of', target_id: 'E-004' },
    ]),
    entity('E-004', 'van_white', box(410, 625, 115, 43), 'visible', 'none'),
    entity('E-005', 'vehicle_car', box(148, 582, 57, 23), 'submerged', 'partial'),
    entity('E-006', 'vehicle_car', box(1122, 568, 58, 22), 'submerged', 'none'),
    entity('E-007', 'people_group', box(850, 448, 130, 52), 'partially_visible', 'partial'),
    entity('E-008', 'vehicle_car', box(665, 466, 25, 24), 'visible', 'none'),
  ],
  questions: [
    question(
      'Q-01',
      'How many rescue boats are on the flooded street?',
      'object_counting',
      '2',
      ['E-001', 'E-002'],
      'count',
      'exact_match',
    ),
    question(
      'Q-02',
      'Are the people on the balcony fully visible, or partly occluded?',
      'occlusion_visibility',
      'Partly occluded by the balcony structure',
      ['E-007'],
      'categorical',
      'normalized_text',
    ),
    question(
      'Q-03',
      'Is the white van E-003 to the left of the white van E-004?',
      'spatial_reasoning',
      'Yes',
      ['E-003', 'E-004'],
      'boolean',
      'exact_match',
    ),
    question(
      'Q-04',
      'Which submerged objects present a hazard to boats landing on the street?',
      'obstacle_identification',
      'Submerged cars E-005 and E-006',
      ['E-005', 'E-006'],
      'categorical',
      'set_match',
    ),
    question(
      'Q-05',
      'Do rescue boats outnumber submerged vehicles on the street?',
      'cross_object_reasoning',
      'No',
      ['E-001', 'E-002', 'E-005', 'E-006'],
      'boolean',
      'exact_match',
    ),
  ],
}

const FLOODED_HIGHWAY: SceneFixture = {
  environment: 'flooded_highway',
  imageUrl: '/demo/scenes/scene-flooded-highway.png',
  entities: [
    entity('E-001', 'vehicle_suv', box(212, 445, 138, 113), 'partially_visible', 'partial'),
    entity('E-002', 'vehicle_sedan', box(490, 385, 115, 60), 'partially_visible', 'none'),
    entity('E-003', 'vehicle_pickup', box(520, 423, 195, 97), 'visible', 'none'),
    entity('E-004', 'vehicle_hatchback', box(516, 517, 162, 90), 'visible', 'none'),
    entity('E-005', 'rescue_boat', box(822, 425, 150, 95), 'visible', 'none'),
    entity('E-006', 'fire_truck', box(1010, 316, 125, 92), 'visible', 'none'),
    entity('E-007', 'van_white', box(893, 362, 94, 76), 'visible', 'none'),
    entity('E-008', 'bridge', box(580, 80, 320, 50), 'visible', 'none'),
    entity('E-009', 'central_barrier', box(650, 280, 160, 488), 'visible', 'none'),
  ],
  questions: [
    question(
      'Q-01',
      'How many cars are partly or fully submerged in the carriageway?',
      'object_counting',
      '4',
      ['E-001', 'E-002', 'E-003', 'E-004'],
      'count',
      'exact_match',
    ),
    question(
      'Q-02',
      'Is the rescue boat (E-005) to the right of the red pickup (E-003)?',
      'spatial_reasoning',
      'Yes',
      ['E-005', 'E-003'],
      'boolean',
      'exact_match',
    ),
    question(
      'Q-03',
      'Is the grey sedan (E-002) occluded by any other object?',
      'occlusion_visibility',
      'No',
      ['E-002'],
      'boolean',
      'exact_match',
    ),
    question(
      'Q-04',
      'What physical structure divides the carriageway into two directions?',
      'obstacle_identification',
      'Central concrete barrier (E-009)',
      ['E-009'],
      'categorical',
      'normalized_text',
    ),
    question(
      'Q-05',
      "Is the fire truck (E-006) positioned beyond the bridge (E-008) from the camera's viewpoint?",
      'cross_object_reasoning',
      'No',
      ['E-006', 'E-008'],
      'boolean',
      'exact_match',
    ),
  ],
}

const AGRICULTURAL_REGION: SceneFixture = {
  environment: 'agricultural_region',
  imageUrl: '/demo/scenes/scene-agricultural-region.png',
  entities: [
    entity('E-001', 'tractor', box(772, 545, 60, 45), 'visible', 'none'),
    entity('E-002', 'grain_silo', box(803, 415, 30, 65), 'visible', 'none'),
    entity('E-003', 'grain_silo', box(834, 430, 34, 50), 'visible', 'none'),
    entity('E-004', 'barn', box(825, 385, 160, 70), 'visible', 'none'),
    entity('E-005', 'farmhouse', box(700, 352, 130, 73), 'visible', 'none'),
    entity('E-006', 'cattle_group', box(1140, 478, 120, 34), 'visible', 'none'),
    entity('E-007', 'vehicle_small', box(884, 532, 34, 23), 'visible', 'none'),
    entity('E-008', 'flooded_field', box(0, 490, 600, 278), 'submerged', 'none'),
  ],
  questions: [
    question(
      'Q-01',
      'How many grain silos are visible?',
      'object_counting',
      '2',
      ['E-002', 'E-003'],
      'count',
      'exact_match',
    ),
    question(
      'Q-02',
      "From the camera's viewpoint, is the tractor (E-001) in front of the farmhouse (E-005)?",
      'spatial_reasoning',
      'Yes',
      ['E-001', 'E-005'],
      'boolean',
      'exact_match',
    ),
    question(
      'Q-03',
      'Are all the cattle fully visible?',
      'occlusion_visibility',
      'Yes',
      ['E-006'],
      'boolean',
      'exact_match',
    ),
    question(
      'Q-04',
      'Which flooded area would block vehicle access along the farm track?',
      'obstacle_identification',
      'The flooded field in the lower-left (E-008)',
      ['E-008'],
      'categorical',
      'normalized_text',
    ),
    question(
      'Q-05',
      'Is the small vehicle (E-007) closer to the barn (E-004) than to the tractor (E-001)?',
      'cross_object_reasoning',
      'Yes',
      ['E-001', 'E-004', 'E-007'],
      'boolean',
      'exact_match',
    ),
  ],
}

export const SCENE_FIXTURES: Record<Environment, SceneFixture> = {
  rural_village: RURAL_VILLAGE,
  urban_settlement: URBAN_SETTLEMENT,
  flooded_highway: FLOODED_HIGHWAY,
  agricultural_region: AGRICULTURAL_REGION,
}

/** Validation outcome a demo task is built to display. */
export type ValidationProfile = 'passed' | 'warning' | 'pending' | 'failed'

export interface TaskBlueprint {
  id: string
  created_at: string
  config: SceneConfig
  profile: ValidationProfile
}

const SEVERITY_ORDER: Record<ValidationStatus, number> = { passed: 0, pending: 1, warning: 2, failed: 3 }

function worstStatus(statuses: ValidationStatus[]): ValidationStatus {
  return statuses.reduce<ValidationStatus>(
    (worst, next) => (SEVERITY_ORDER[next] > SEVERITY_ORDER[worst] ? next : worst),
    'passed',
  )
}

function questionStatus(profile: ValidationProfile, index: number): ValidationStatus {
  if (profile === 'pending') return 'pending'
  if (profile === 'warning' && index === 2) return 'warning'
  return 'passed'
}

function buildValidation(questions: VisualQuestion[], profile: ValidationProfile, validatedAt: string): ValidationReport {
  const evidenceStatus = worstStatus(questions.map((item) => item.validation_status))
  const flagged = questions.find((item) => item.validation_status === 'warning')

  const checks: ValidationCheck[] = [
    {
      id: 'image',
      label: 'Image generated successfully',
      status: 'passed',
      detail: 'Scene rendered at 1408 × 768 with no decoding errors.',
    },
    {
      id: 'ground_truth',
      label: 'Ground-truth metadata consistency',
      status: 'passed',
      detail: 'Entity classes, boxes and relationships agree with the rendered scene.',
    },
    {
      id: 'evidence',
      label: 'Question-to-evidence consistency',
      status: evidenceStatus,
      detail: flagged
        ? `${flagged.id} cites evidence whose visibility is partial; the answer is ambiguous.`
        : evidenceStatus === 'pending'
          ? 'Evidence links are awaiting confirmation.'
          : 'Every cited entity ID exists and supports its question.',
    },
    {
      id: 'reference',
      label: 'Reference-answer verification',
      status: profile === 'pending' ? 'pending' : 'passed',
      detail:
        profile === 'pending'
          ? 'Second independent check of the reference answers is still running.'
          : 'Reference answers recomputed from ground truth and matched.',
    },
  ]

  return {
    status: worstStatus(checks.map((check) => check.status)),
    checks,
    validated_at: validatedAt,
  }
}

export function describeTask(config: SceneConfig): string {
  return `${ENVIRONMENT_LABELS[config.environment]} with ${FLOOD_SEVERITY_LABELS[config.flood_severity].toLowerCase()} flooding under ${WEATHER_LABELS[config.weather].toLowerCase()} conditions, captured from ${CAMERA_LABELS[config.camera_perspective].toLowerCase()} perspective.`
}

/** Builds a complete demo task from a blueprint and its scene fixture. */
export function buildDemoTask(blueprint: TaskBlueprint): VisualTask {
  const fixture = SCENE_FIXTURES[blueprint.config.environment]
  const failed = blueprint.profile === 'failed'

  if (failed) {
    return {
      id: blueprint.id,
      status: 'failed',
      generation_stage: null,
      error: 'Image generation timed out after 120 seconds. No scene was produced.',
      created_at: blueprint.created_at,
      description: describeTask(blueprint.config),
      config: blueprint.config,
      image: null,
      entities: [],
      questions: [],
      validation: null,
    }
  }

  const questions: VisualQuestion[] = fixture.questions.map((item, index) => ({
    ...item,
    validation_status: questionStatus(blueprint.profile, index),
  }))

  return {
    id: blueprint.id,
    status: 'completed',
    generation_stage: null,
    error: null,
    created_at: blueprint.created_at,
    description: describeTask(blueprint.config),
    config: blueprint.config,
    image: { url: fixture.imageUrl, width: DEMO_IMAGE_WIDTH, height: DEMO_IMAGE_HEIGHT },
    entities: fixture.entities,
    questions,
    validation: buildValidation(questions, blueprint.profile, blueprint.created_at),
  }
}

const DAY_MS = 86_400_000

function daysBefore(base: string, days: number, hours = 0): string {
  return new Date(new Date(base).getTime() - days * DAY_MS - hours * 3_600_000).toISOString()
}

const SEED_BASE = '2026-03-12T09:14:00.000Z'

const SEED_CONFIGS: Array<{
  environment: Environment
  capability: Capability
  difficulty: SceneConfig['difficulty']
  flood_severity: SceneConfig['flood_severity']
  weather: SceneConfig['weather']
  camera_perspective: SceneConfig['camera_perspective']
  profile: ValidationProfile
  daysAgo: number
}> = [
  { environment: 'rural_village', capability: 'object_counting', difficulty: 'hard', flood_severity: 'severe', weather: 'heavy_rainfall', camera_perspective: 'aerial_drone', profile: 'passed', daysAgo: 0 },
  { environment: 'urban_settlement', capability: 'occlusion_visibility', difficulty: 'expert', flood_severity: 'extreme', weather: 'overcast', camera_perspective: 'high_angle_drone', profile: 'warning', daysAgo: 1 },
  { environment: 'flooded_highway', capability: 'spatial_reasoning', difficulty: 'medium', flood_severity: 'moderate', weather: 'clear', camera_perspective: 'aerial_drone', profile: 'passed', daysAgo: 2 },
  { environment: 'agricultural_region', capability: 'obstacle_identification', difficulty: 'hard', flood_severity: 'severe', weather: 'fog', camera_perspective: 'oblique_aerial', profile: 'passed', daysAgo: 3 },
  { environment: 'rural_village', capability: 'cross_object_reasoning', difficulty: 'expert', flood_severity: 'severe', weather: 'overcast', camera_perspective: 'high_angle_drone', profile: 'passed', daysAgo: 4 },
  { environment: 'urban_settlement', capability: 'object_counting', difficulty: 'easy', flood_severity: 'low', weather: 'clear', camera_perspective: 'aerial_drone', profile: 'passed', daysAgo: 5 },
  { environment: 'flooded_highway', capability: 'mixed', difficulty: 'hard', flood_severity: 'extreme', weather: 'heavy_rainfall', camera_perspective: 'oblique_aerial', profile: 'warning', daysAgo: 6 },
  { environment: 'agricultural_region', capability: 'spatial_reasoning', difficulty: 'medium', flood_severity: 'moderate', weather: 'fog', camera_perspective: 'aerial_drone', profile: 'passed', daysAgo: 8 },
  { environment: 'rural_village', capability: 'occlusion_visibility', difficulty: 'medium', flood_severity: 'moderate', weather: 'overcast', camera_perspective: 'aerial_drone', profile: 'passed', daysAgo: 9 },
  { environment: 'urban_settlement', capability: 'obstacle_identification', difficulty: 'hard', flood_severity: 'severe', weather: 'heavy_rainfall', camera_perspective: 'high_angle_drone', profile: 'pending', daysAgo: 11 },
  { environment: 'flooded_highway', capability: 'cross_object_reasoning', difficulty: 'expert', flood_severity: 'extreme', weather: 'clear', camera_perspective: 'oblique_aerial', profile: 'failed', daysAgo: 13 },
  { environment: 'agricultural_region', capability: 'object_counting', difficulty: 'easy', flood_severity: 'low', weather: 'clear', camera_perspective: 'aerial_drone', profile: 'passed', daysAgo: 14 },
]

/** Pre-populated demo history: every blueprint is a previously generated task. */
export const SEED_BLUEPRINTS: TaskBlueprint[] = SEED_CONFIGS.map((seed, index) => ({
  id: `AV-2026-${String(142 - index * 2 - (index > 4 ? 1 : 0)).padStart(4, '0')}`,
  created_at: daysBefore(SEED_BASE, seed.daysAgo),
  profile: seed.profile,
  config: {
    environment: seed.environment,
    flood_severity: seed.flood_severity,
    weather: seed.weather,
    camera_perspective: seed.camera_perspective,
    capability: seed.capability,
    difficulty: seed.difficulty,
    additional_instructions: null,
    seed: 10_000 + index * 737,
  },
}))
