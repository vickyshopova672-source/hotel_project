import { MantineProvider, NumberInput } from "@mantine/core";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { normalizeNumber } from "./pasteNumber";
import { theme } from "./theme";

it.each([
  ["129,90", "129.90"],
  ["129.90", "129.90"],
  ["1 234,50", "1234.50"],
  ["1.234,50", "1234.50"],
  ["1,234.50", "1234.50"],
  ["15", "15"],
])("reads %s as %s", (text, expected) => {
  expect(normalizeNumber(text)).toBe(expected);
});

it.each(["129,90", "129.90"])("keeps the cents of a pasted %s", async (text) => {
  render(
    <MantineProvider theme={theme}>
      <NumberInput aria-label="Цена" suffix=" €" decimalScale={2} />
    </MantineProvider>,
  );
  await userEvent.click(screen.getByLabelText("Цена"));
  await userEvent.paste(text);
  expect(screen.getByLabelText("Цена")).toHaveValue("129.90 €");
});
