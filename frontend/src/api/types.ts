import type { components } from "./schema";

type S = components["schemas"];
export type Listing = S["ListingDetail"];
export type ListingCard = S["ListingCard"];
export type ListingCreate = S["ListingCreate"];
export type ListingUpdate = S["ListingUpdate"];
export type Community = S["CommunityOut"];
export type Membership = S["MembershipOut"];
export type Member = S["MemberOut"];
export type Exchange = S["ExchangeOut"];
export type Notification = S["NotificationOut"];
export type SearchResult = S["SearchResult"];
export type SearchResponse = S["SearchResponse"];
export type Wanted = S["WantedOut"];
export type Report = S["ReportOut"];
export type Profile = S["ProfileOut"];
export type PhotoListing = S["PhotoListingResult"];
export type Draft = S["ListingDraft"];
export type TokenPair = S["TokenOut"];

export const CATEGORIES = [
  "appliances", "bags", "bamboo_cane", "banana_fibre", "books", "broken_furniture",
  "building_materials", "calculators", "clothing", "coconut_husks", "coconut_shells",
  "computer_accessories", "electronics", "fabric_offcuts", "footwear", "furniture",
  "glass", "kitchen", "lab", "metal_scraps", "music", "old_tyres", "paddy_straw",
  "paper_cardboard", "plastics", "sports", "stationery", "tools", "toys", "uniforms",
  "wood", "other",
] as const; // prettier-ignore
export const CONDITIONS = ["new", "good", "fair", "worn"] as const;
export const LISTING_TYPES = ["donate", "swap", "borrow", "sell"] as const;
export const LANGS = ["en", "si", "ta"] as const;
export type Lang = (typeof LANGS)[number];

// Endpoints that return plain dictionaries are not described in detail by the OpenAPI file, so they are typed here.
export interface ImpactSummary {
  scope: { community_id: string | null; community: string | null };
  items_reused: number;
  completed_exchanges: number;
  approved_quantity: number;
  reuse_rate: number | null;
  purchases_avoided: number;
  estimated_savings: { amount: number; currency: string; is_estimate: boolean };
  active_listings: number;
  members: number;
  by_category: { category: string; items: number }[];
  weekly: { week: string; items: number }[];
  notes: string[];
}

export interface AdminStats {
  users: number;
  communities: Record<string, number>;
  listings_by_status: Record<string, number>;
  exchanges_by_status: Record<string, number>;
  open_reports: number;
  unverified_communities: number;
}

export interface LearningMetrics {
  enabled: boolean;
  decisions_total: number;
  decisions_with_a_request: number;
  decisions_without_a_request: number;
  rewards_recorded: number;
  outcomes_pending: number;
  by_strategy: Record<string, { decisions: number; rewarded: number; mean_reward: number | null }>;
  cumulative_mean_reward: { n: number; mean: number }[];
  model_version: string | null;
  caveat: string;
}

export interface LearningPolicy {
  enabled: boolean;
  model: string;
  features: string[];
  updates_per_arm: Record<string, number>;
  arms: Record<string, { weights: Record<string, number>; expected_reward_by_context: Record<string, number> }>;
  static_baseline_weights: Record<string, number>;
  note: string;
}

export interface SimulationResult {
  synthetic: boolean;
  disclaimer: string;
  config: { n_users: number; seeds: number; reward_delay_steps: number; exploration_v: number };
  policies: Record<string, { mean_reward: number; std_across_seeds: number; last_quarter_mean: number }>;
  adaptive_minus_static: { overall_mean: number; last_quarter_mean: number; seeds_adaptive_won_last_quarter: number };
  oracle_headroom_over_static: number;
  curves: Record<string, number[]>;
  verdict: string;
}
