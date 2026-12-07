import { describe, expect, it } from "vitest";
import { displayDescription } from "./display-copy-ko";

describe("Korean display copy", () => {
  const source = "收集网站API接口时调用该skill。";

  it("localizes the shipped text for the Korean interface", () => {
    expect(displayDescription("ko", source)).toBe("웹사이트의 API 목록을 다루는 스킬입니다.");
    expect(displayDescription("zh", source)).toBe(source);
  });

  it("preserves edited descriptions and empty values", () => {
    expect(displayDescription("ko", source + " 사용자 메모")).toBe(source + " 사용자 메모");
    expect(displayDescription("ko", undefined)).toBe("");
  });
});
