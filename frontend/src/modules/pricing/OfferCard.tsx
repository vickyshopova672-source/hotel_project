import { Anchor, Group, Paper, Table, Text } from "@mantine/core";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { useLabels } from "../../i18n/useLabels";
import type { Offer } from "./api";

/** A room type under a rate plan: the price and how it adds up, or why it cannot be sold. */
export function OfferCard({ offer, children }: { offer: Offer; children?: ReactNode }) {
  const { t } = useTranslation();
  const { formatDate, formatMoney } = useLabels();
  const [open, setOpen] = useState(false);

  const lineText = (line: Offer["nights"][number]["lines"][number]) => {
    if (line.kind === "discount") return t("prices.lineDiscount", { total: line.guests ?? 0 });
    if (line.kind === "extra") return t("prices.lineExtra", { name: line.age_group_name ?? "" });
    return t("prices.lineRoom");
  };
  return (
    <Paper
      withBorder
      p="md"
      component="section"
      aria-label={`${offer.room_type_name}, ${offer.rate_plan_name}`}
    >
      <Group justify="space-between">
        <div>
          <Text fw={600}>{offer.room_type_name}</Text>
          <Text size="sm" c="dimmed">
            {offer.rate_plan_name}
          </Text>
        </div>
        {offer.total !== null && (
          <Group>
            <Anchor component="button" type="button" size="sm" onClick={() => setOpen(!open)}>
              {open ? t("prices.hideDetails") : t("prices.showDetails")}
            </Anchor>
            <Text fw={700} size="xl">
              {formatMoney(offer.total)}
            </Text>
            {children}
          </Group>
        )}
      </Group>
      {offer.problems.map((problem) => (
        <Text key={problem} size="sm" c="orange.8" mt="xs">
          {problem}
        </Text>
      ))}
      {open && (
        <Table mt="sm">
          <Table.Tbody>
            {offer.nights.map((night) => (
              <Table.Tr key={night.day}>
                <Table.Td>{formatDate(night.day)}</Table.Td>
                <Table.Td>
                  {night.lines.map((line, index) => (
                    <Text key={index} size="sm">
                      {lineText(line)}: {formatMoney(line.amount)}
                    </Text>
                  ))}
                </Table.Td>
                <Table.Td ta="right" fw={600}>
                  {formatMoney(night.total)}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Paper>
  );
}
