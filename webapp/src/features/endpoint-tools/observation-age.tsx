import { useEffect, useState } from "react";

const minute = 60_000;
const relativeTime = new Intl.RelativeTimeFormat("ru");
const units = [
  { unit: "day", minutes: 1440 },
  { unit: "hour", minutes: 60 },
  { unit: "minute", minutes: 1 },
] as const;

export function ObservationAge({ collectedAt }: { collectedAt: string }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), minute);
    return () => window.clearInterval(timer);
  }, []);

  const elapsed = now - Date.parse(collectedAt);
  if (!Number.isFinite(elapsed) || elapsed < 0) return <span>Не определена</span>;
  if (elapsed < minute) return <span>Менее минуты назад</span>;

  const minutes = Math.floor(elapsed / minute);
  const scale = units.find(candidate => minutes >= candidate.minutes) ?? units[2];
  return <span>{relativeTime.format(-Math.floor(minutes / scale.minutes), scale.unit)}</span>;
}
