import fs from "node:fs";
import { tinyhztest } from "./tinyhztest.js";
import type { City } from "./types.js";

function corridorCity(): City {
  const file = process.env.LIFELOG_CITY_JOB;
  if (!file) return {...tinyhztest, id:"lifelog-no-job"};
  const j = JSON.parse(fs.readFileSync(file,"utf8"));
  const v = j.bbox;
  const {west, south, east, north} = v;
  if (typeof j.id !== "string" || !/^lifelog-[a-f0-9]{16}$/.test(j.id) ||
      ![west,south,east,north].every(Number.isFinite) || west<70 || east>140 ||
      south<15 || north>56 || west>=east || south>=north || east-west>.12 || north-south>.12) {
    throw new Error("Invalid LifeLog regional extent");
  }
  return {...tinyhztest, id:j.id, title:"LifeLogRPG region",
    origin:{lon:(west+east)/2,lat:(south+north)/2},bbox:v,
    limits:{kind:"built-up"}, walk:false};
}
export const lifelog = corridorCity();
