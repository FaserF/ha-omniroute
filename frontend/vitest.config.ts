import { defineFaserfVitest } from "@faserf/toolchain/vitest";

export default defineFaserfVitest({
  test: {
    server: { deps: { inline: [/^@faserf\//] } },
  },
});
