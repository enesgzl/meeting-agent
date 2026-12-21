import { describe, expect, it } from "vitest";
import { texts } from "./i18n";
import { clock, daysLeft, dueText, lineAt, matches, split, squeeze, initials, monthText } from "./lib";

describe("time", () => {
  it("formats positions", () => {
    expect([0, 99, 3725].map(clock)).toEqual(["0:00", "1:39", "1:02:05"]);
  });
  it("counts days over a clock change", () => {
    expect(daysLeft("2026-04-01", "2026-03-28")).toBe(4);
    expect(daysLeft("2026-12-20", "2026-12-21")).toBe(-1);
  });
  it("names a late day", () => {
    expect(dueText("2000-01-01", texts.tr, "tr")).toMatch(/gün geçti$/);
  });
});

describe("transcript", () => {
  const lines = [{ start: 2 }, { start: 5 }, { start: 9 }];
  it("finds the line being spoken", () => {
    expect([0, 2, 4.9, 5, 60].map((x) => lineAt(lines, x))).toEqual([-1, 0, 0, 1, 2]);
    expect(lineAt([], 3)).toBe(-1);
  });
  it("searches the Turkish way", () => {
    expect(matches("ışık", "IŞIK açık")).toBe(true);
    expect(matches("istanbul", "İSTANBUL")).toBe(true);
    expect(matches("#bütçe", "bütçe")).toBe(true);
    expect(matches("ali", null, "Veli")).toBe(false);
  });
  it("splits text around matches without losing any", () => {
    const parts = split("Kaan, kaan!", "kaan");
    expect(parts.map((x) => x.hit)).toEqual([true, false, true, false]);
    expect(parts.map((x) => x.text).join("")).toBe("Kaan, kaan!");
  });
});

it("keeps the loudest bar when squeezing", () => {
  expect(squeeze([0, 1, 0, 0, 0.5, 0], 3)).toEqual([1, 0, 0.5]);
});

test("initials use Turkish capitals and at most two words", () => {
  expect(initials("ilker")).toBe("İ");
  expect(initials(" Ayşe Nur  Kaya ")).toBe("AK");
});

test("month headings follow the language", () => {
  expect(monthText("2026-12-21T10:30", "tr")).toBe("Aralık 2026");
  expect(monthText("2026-12-21", "en")).toBe("December 2026");
});
