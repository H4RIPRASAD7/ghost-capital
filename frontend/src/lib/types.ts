export type DataStatus = "LIVE" | "DELAYED" | "UNAVAILABLE";

export interface Quote {
  symbol: string;
  name?: string | null;
  status: DataStatus;
  source: string;
  last: number | null;
  bid: number | null;
  ask: number | null;
  prev_close: number | null;
  open: number | null;
  day_high: number | null;
  day_low: number | null;
  volume: number | null;
  change: number | null;
  change_pct: number | null;
  as_of: string | null;
  currency?: string | null;
  error?: string | null;
  extra?: { stored?: boolean };
}

export interface Instrument {
  symbol: string;
  name: string;
  asset_class: string;
  exchange: string;
  currency: string;
  sector: string | null;
  region: string;
  tradable: boolean;
  market_hours: string;
}

export interface Order {
  id: number;
  symbol: string;
  side: "BUY" | "SELL";
  order_type: string;
  quantity: number;
  filled_quantity: number;
  avg_fill_price: number | null;
  limit_price: number | null;
  stop_price: number | null;
  trail_amount: number | null;
  trail_percent: number | null;
  triggered: boolean;
  time_in_force: string;
  status: string;
  reject_reason: string | null;
  parent_id: number | null;
  oco_group: string | null;
  stop_loss: number | null;
  take_profit: number | null;
  expires_at: string | null;
  created_at: string;
  currency?: string;
  source?: "MANUAL" | "ALGO";
  algo_id?: number | null;
  algo_name?: string | null;
}

export interface PositionRow {
  symbol: string;
  name: string;
  asset_class: string;
  sector: string | null;
  quantity: number;
  avg_price: number;
  mark: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pct: number | null;
  day_change_value: number | null;
  weight_pct: number | null;
  direction: "LONG" | "SHORT";
  quote_status: DataStatus;
  quote_as_of: string | null;
  currency?: string;
  mark_usd?: number | null;
  fx_rate?: number | null;
  algo_quantity?: number;
  manual_quantity?: number;
}

export interface Summary {
  simulated: true;
  currency: string;
  margin_enabled: boolean;
  starting_cash: number;
  cash: number;
  equity: number;
  long_value: number;
  short_value: number;
  gross_exposure: number;
  invested_capital: number;
  buying_power: number;
  reserved_for_orders: number;
  margin_requirement: number | null;
  unrealized_pnl: number;
  realized_pnl_gross: number;
  realized_pnl_net: number;
  commissions_paid: number;
  total_pnl: number;
  total_return_pct: number;
  daily_pnl: number | null;
  priced_ok: boolean;
  positions: PositionRow[];
  allocation_by_class: Record<string, number>;
  allocation_by_sector: Record<string, number>;
  settings: Record<string, number>;
  fx?: Record<string, { usd_per_unit: number | null; as_of: string | null; source: string | null }>;
  fx_fee_bps?: number;
}

export interface Bar { time: number; open: number; high: number; low: number; close: number; volume: number }
