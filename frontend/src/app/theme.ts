import { createTheme, NumberInput } from "@mantine/core";

import { pasteNumber } from "./pasteNumber";

export const theme = createTheme({
  components: {
    // "55,5" and "55.5" are the same number; without this the comma is lost and it becomes 555.
    NumberInput: NumberInput.extend({
      defaultProps: { allowedDecimalSeparators: [",", "."], onPaste: pasteNumber },
    }),
  },
  primaryColor: "teal",
  defaultRadius: "md",
  fontFamily: "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
});
