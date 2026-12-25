import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import type { Realm, TradeListingRow, TradeSearchResult } from '../types/ipc';

const CONFIRM_MS = 20_000;
const DOUBLE_CLICK_MS = 700;

function preventRepeat(e: KeyboardEvent) {
  if (e.repeat && (e.key === 'Enter' || e.key === ' ')) e.preventDefault();
}

function whisperText(row: TradeListingRow) {
  if (row.is_instant) return '';
  if (row.whisper?.trim()) return row.whisper.trim();
  const seller = row.character?.trim() || row.account?.trim();
  const item = row.item_name_en?.trim() || row.item_type_en?.trim();
  return seller && item ? `@${seller} Hi, I would like to buy your ${item}` : '';
}

type Confirmation = { row: TradeListingRow; travelId: string; expires: number };
type Scope = { realm: Realm; firstPage?: TradeListingRow[]; confirm?: Confirmation };

/** A listing action only belongs to the search that rendered its button. */
export function useTradeTravel(realm: Realm, result: TradeSearchResult | null, compact = false) {
  // Loading more clones the result envelope to update warnings but keeps
  // the first page. A fresh search (even with the same query ID) replaces it.
  const firstPage = result?.listings;
  const active = useRef<Scope | null>(null);
  const locked = useRef(false);
  const nextClick = useRef(0);
  const [cooling, setCooling] = useState(false);
  const [pending, setPending] = useState<TradeListingRow | null>(null);
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const [toast, setToast] = useState<{ text: string; row?: TradeListingRow } | null>(null);
  const toastTimer = useRef<number | undefined>(undefined);

  function flashToast(text: string, duration = 2000, row?: TradeListingRow) {
    window.clearTimeout(toastTimer.current);
    setToast(text ? { text, row } : null);
    if (text) toastTimer.current = window.setTimeout(() => setToast(null), duration);
  }

  useLayoutEffect(() => {
    active.current = { realm, firstPage };
    setConfirmation(null);
    setToast(previous => previous?.row ? null : previous);
    return () => { active.current = null; };
  }, [realm, firstPage]);
  useLayoutEffect(() => () => window.clearTimeout(toastTimer.current), []);
  useLayoutEffect(() => {
    if (!cooling) return;
    const timer = window.setTimeout(() => setCooling(false), DOUBLE_CLICK_MS);
    return () => window.clearTimeout(timer);
  }, [cooling]);
  useLayoutEffect(() => {
    if (!confirmation) return;
    const timer = window.setTimeout(() => {
      if (active.current?.confirm !== confirmation) return;
      delete active.current.confirm;
      setConfirmation(null);
    }, Math.max(0, confirmation.expires - Date.now()));
    return () => window.clearTimeout(timer);
  }, [confirmation]);

  function action(row: TradeListingRow) {
    const valid = !!firstPage && result?.ok && result.realm === realm;
    const travelId = row.is_instant ? row.travel_id?.trim() : '';
    const whisper = whisperText(row);
    const ask = confirmation?.row === row && confirmation.travelId === travelId ? confirmation : null;
    const fee = row.fee > 0 ? `（需 ${row.fee.toLocaleString()} 金币）` : '';
    const label = !valid ? '请刷新' : pending === row ? '处理中'
      : whisper ? (compact ? '密语' : '复制密语') : !travelId ? '去官盘'
      : ask ? '确认传送' : row.travel_ready ? '传送' : '核验传送';
    const title = !valid ? '请重新搜索当前区服的挂单'
      : whisper ? '复制交易密语，回到游戏私聊卖家'
      : !travelId ? '此挂单缺少交易信息，请刷新或到官盘操作。按住 Shift 点击可用浏览器打开'
      : ask ? `确认前往该卖家的藏身处${fee}`
      : `${row.travel_ready ? '前往' : '先核验此挂单，再请求前往'}卖家的藏身处${fee}`;

    async function onClick(event?: MouseEvent) {
      const scope = active.current;
      if (!valid || !scope || scope.firstPage !== firstPage || scope.realm !== realm || locked.current ||
          (event?.detail ?? 0) > 1 || (travelId && Date.now() < nextClick.current)) return;
      if (ask && ask !== scope.confirm) return;
      if (ask && Date.now() >= ask.expires) {
        delete scope.confirm;
        setConfirmation(null);
        flashToast('确认已过期，请重新核验挂单。', 5000, row);
        return;
      }
      // Lock synchronously, before either the IPC promise or the next render.
      locked.current = true;
      delete scope.confirm;
      setConfirmation(null);
      setPending(row);
      flashToast('');
      const notify = (text: string, duration = 6500) => {
        if (active.current === scope) flashToast(text, duration, row);
      };
      try {
        if (whisper) {
          await navigator.clipboard.writeText(whisper);
          notify(`已复制交易密语：${row.account || '卖家'}`, 2500);
        } else if (!travelId) {
          await api.openMarketPortal(realm, result, Boolean(event?.shiftKey));
        } else {
          const reply = await api.trade2TeleportHideout(realm, travelId, Boolean(ask));
          if (active.current !== scope) return;
          if (reply.confirm) {
            scope.confirm = { row, travelId, expires: Date.now() + CONFIRM_MS };
            setConfirmation(scope.confirm);
            notify(reply.error || '市集需要再次确认，请在 20 秒内点击该条「确认传送」。', CONFIRM_MS);
          } else if (reply.ok) {
            notify(reply.message || '市集已受理传送请求，请切回游戏查看。');
          } else {
            notify(reply.error || (reply.need_cookie
              ? '请在主窗口切到对应区服，点击「绑定凭证」后重新搜索。'
              : '传送请求未成功，请刷新挂单或前往官盘确认。'));
          }
        }
      } catch {
        notify(whisper ? '密语复制失败，请检查剪贴板权限。' : !travelId
          ? '官盘打开失败，请按住 Shift 点击用浏览器打开。'
          : '传送请求状态未知，请先切回游戏查看。');
      } finally {
        locked.current = false;
        if (active.current) {
          // Match the native cooldown after the reply, not before a slow request.
          if (travelId) {
            nextClick.current = Date.now() + DOUBLE_CLICK_MS;
            setCooling(true);
          }
          setPending(null);
        }
      }
    }
    const disabled = !valid || Boolean(pending) || Boolean(travelId && cooling && Date.now() < nextClick.current);
    return { label, title, disabled, onClick, onKeyDown: preventRepeat };
  }

  return { action, toastMsg: toast?.text, flashToast };
}
