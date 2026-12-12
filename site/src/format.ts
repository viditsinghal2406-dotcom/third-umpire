// Which format the visitor is looking at. Carried in the address as ?f=..., so every #/ link keeps it.
export const FORMATS: [string, string][] = [["ipl", "IPL"], ["t20i", "T20 internationals"], ["odi", "ODIs"], ["test", "Tests"]];

const asked = typeof location === "undefined" ? null : new URLSearchParams(location.search).get("f");
export const FMT = FORMATS.some(([id]) => id === asked) ? asked! : "ipl";
export const LABEL = FORMATS.find(([id]) => id === FMT)![1];
export const IPL = FMT === "ipl";

/** The same page in another format. */
export const inFormat = (id: string, hash: string) => `?f=${id}${hash}`;
