export type KnowledgeNature =
  | 'concept'
  | 'procedure'
  | 'processus'
  | 'raisonnement';

export type LabMetricRow = {
  id: string;
  metric: string;
  value: string;
  interpretation: string;
};

export type ConceptBrick = {
  id: string;
  phaseTitle: string;
  title: string;
  shortTitle?: string;
  slideReference: string;
  knowledgeNature: KnowledgeNature;
  learningObjective: string;
  prediction: {
    scenario: string;
    prompt: string;
    insightAfterReveal: string;
    targetedMisconception: string;
  };
  lab: {
    title: string;
    parameterLabel: string;
    min: number;
    max: number;
    step: number;
    defaultValue: number;
    formatParameter?: (val: number) => string;
    computeRows: (val: number) => LabMetricRow[];
  };
  slideEssentials: {
    coreThesis: string;
    formulas: Array<{label: string; latex: string}>;
    boundaryCounterExample: string;
    analogy?: {
      mapping: string;
      whereItBreaks: string;
    };
    examTrap: string;
  };
  calculation: {
    statement: string;
    orderOfMagnitudeHint: string;
    expectedValue: number;
    tolerance: number;
    unit: string;
    hint1: string;
    hint2: string;
    workedSolution: string;
  };
  hingeQuestion: {
    question: string;
    options: Array<{
      value: string;
      label: string;
      misconceptionTag?: string;
    }>;
    correctValue: string;
    feedbackExplanation: string;
  };
  spacedRecall: Array<{
    interval: 'J+2' | 'J+7';
    question: string;
    expectedKeyPoints: string;
    isBoundaryQuestion?: boolean;
  }>;
};

export type RecallItem = {
  id: string;
  brickId: string;
  brickTitle: string;
  question: string;
  expectedKeyPoints: string;
  isBoundaryQuestion?: boolean;
  interval: 'J+2' | 'J+7';
  dueDate: string;
  completedAt?: string | null;
};

export type CourseProgress = {
  courseSlug: string;
  updatedAt: string;
  totalBricks: number;
  completedBrickIds: string[];
  misconceptionsFlagged: string[];
  recallQueue: RecallItem[];
};
