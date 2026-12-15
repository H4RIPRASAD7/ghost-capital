/** Robot activity stays on the main view for 2 hours, then moves to the archive. Nothing is deleted:
 *  the underlying signals and logs are the permanent audit trail. */
export const RECENT_HOURS = 2;
const RECENT_MS = RECENT_HOURS * 3600 * 1000;

export function splitRecent<T>(items: T[] | null | undefined, time: (x: T) => string | null | undefined) {
  const now = Date.now();
  const recent: T[] = [], archive: T[] = [];
  for (const x of items || []) {
    const t = time(x);
    (t && now - new Date(t).getTime() <= RECENT_MS ? recent : archive).push(x);
  }
  return { recent, archive };
}
