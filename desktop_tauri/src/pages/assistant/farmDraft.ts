import type { FarmCommitRow, FarmPreview } from '../../types/ipc';

export const MAX_TEXT_BYTES = 64 * 1024;
const MAX_COST = 1_000_000_000;
const MAX_QUANTITY = 1_000_000;
const PREVIEW_MS = 5 * 60_000;

export interface FarmEdit {
  selected: boolean;
  quantity: string;
  price: string;
}

export interface FarmDraft {
  scope: string;
  runId: string;
  text: string;
  startedAt: number;
  preview: FarmPreview;
  edits: FarmEdit[];
}

export function farmDraft(scope: string, runId: string, text: string, startedAt: number, preview: FarmPreview): FarmDraft {
  if (!preview?.token?.trim() || !Array.isArray(preview.quotes) ||
      !preview.quotes.length || preview.quotes.length > 100 || preview.quotes.some(q => !q.name?.trim())) {
    throw new Error('未收到有效预览，请核对物品名或拆分清单后重试。');
  }
  return {
    scope, runId, text, startedAt, preview,
    edits: preview.quotes.map(q => ({
      selected: true, quantity: String(q.quantity), price: q.unit_ex == null ? '' : String(q.unit_ex),
    })),
  };
}

export function parseEx(text: string): number | null {
  const value = text.trim();
  if (!value) return null;
  if (!/^(?:\d+\.?\d*|\.\d+)$/.test(value)) return NaN;
  const parsed = Number(value);
  return parsed >= 0 && parsed <= MAX_COST ? parsed : NaN;
}

export function readEdit(edit: FarmEdit) {
  const quantity = /^\d+$/.test(edit.quantity.trim()) ? Number(edit.quantity) : NaN;
  const price = parseEx(edit.price);
  const valid = Number.isInteger(quantity) && quantity > 0 && quantity <= MAX_QUANTITY &&
    (price === null || Number.isFinite(price));
  return { quantity, price, valid, total: valid && price !== null ? quantity * price : null };
}

export function farmPlan(scope: string, runId: string, text: string, cost: string, draft: FarmDraft | null, now: number) {
  const costEx = parseEx(cost) ?? 0;
  const rows: FarmCommitRow[] = [];
  if (!scope || !runId) return { error: '请选择本轮可记账的地图。' };
  if (!Number.isFinite(costEx)) return { error: '投入应为 0 至 10 亿 E。' };
  if (!text.trim()) {
    return costEx > 0 ? { token: '', rows, costEx, income: 0, unpriced: 0 } : { error: '' };
  }
  if (!draft || draft.scope !== scope || draft.runId !== runId || draft.text !== text) {
    return { error: '请先预览当前地图的清单。' };
  }
  if (now < draft.startedAt || now - draft.startedAt >= PREVIEW_MS) {
    return { error: '预览已过期，请重新预览并核对报价。' };
  }
  let income = 0;
  let unpriced = 0;
  for (const [index, edit] of draft.edits.entries()) {
    if (!edit.selected) continue;
    const { quantity, price, valid, total } = readEdit(edit);
    if (!valid) return { error: `第 ${index + 1} 行：数量须为 1 至 100 万的整数，单价可留空或输入 0 至 10 亿 E。` };
    if (total === null) unpriced++;
    else income += total;
    rows.push({ index, quantity, unit_ex: price });
  }
  if (!rows.length) return { error: '请勾选物品；若只记投入，请先清空清单。' };
  return { token: draft.preview.token, rows, costEx, income, unpriced };
}
