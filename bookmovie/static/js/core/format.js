/** Formatação de datas, durações e cores. */

export const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** "2027-01-07" -> "7 jan" (ou "em 7 de jan." com long=true); o ano só aparece se não for o atual. */
export function formatDate(iso, long = false) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  const year = y !== new Date().getFullYear() ? ` ${y}` : "";
  return long ? `em ${d} de ${MONTHS[m - 1]}.${year}` : `${d} ${MONTHS[m - 1]}${year}`;
}

/** 125 -> "2h05" */
export function formatRuntime(minutes) {
  if (!minutes) return "";
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours}h${String(minutes % 60).padStart(2, "0")}` : `${minutes} min`;
}

export const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;

function hueFor(text) {
  let hash = 0;
  for (const ch of text) hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
  return hash % 360;
}

/** Fundo colorido (sempre o mesmo para o mesmo título) para quando não há capa. */
export function coverGradient(title) {
  const hue = hueFor(title || "?");
  return `linear-gradient(160deg, hsl(${hue} 65% 42%), hsl(${(hue + 50) % 360} 70% 18%) 70%, #0a1020)`;
}

export const cssUrl = (url) => `url("${encodeURI(url)}")`;
