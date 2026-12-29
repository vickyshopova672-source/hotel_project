import { Alert, Anchor, Group, Paper, Table, Text } from "@mantine/core";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { usePermissions } from "../../auth/permissions";
import { useLabels } from "../../i18n/useLabels";
import type { Offer } from "./api";
import { Conditions } from "./Conditions";

interface OfferCardProps {
  offer: Offer;
  hotelId: string;
  children?: ReactNode;
}

/** A room type under a rate plan: the price and how it adds up, or why it cannot be sold. */
export function OfferCard({ offer, hotelId, children }: OfferCardProps) {
  const { t } = useTranslation();
  const canSetPrices = usePermissions()("prices.manage");
  const { formatDate, formatMoney } = useLabels();
  const [open, setOpen] = useState(false);

  const planPage = `/hotels/${hotelId}/rate-plans/${offer.rate_plan}`;
  const whereToEnter =
    offer.missing === "price"
      ? `${planPage}?tab=calendar&month=${(offer.missing_day ?? "").slice(0, 7)}`
      : `${planPage}?tab=extra`;

  const lineText = (line: Offer["nights"][number]["lines"][number]) => {
    if (line.kind === "discount") return t("prices.lineDiscount", { total: line.guests ?? 0 });
    if (line.kind === "extra") return t("prices.lineExtra", { name: line.age_group_name ?? "" });
    if (line.kind === "child") return t("prices.lineChild", { name: line.age_group_name ?? "" });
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
        <div style={{ flex: "1 1 240px" }}>
          <Text fw={600}>{offer.room_type_name}</Text>
          <Text size="sm" c="dimmed">
            {offer.rate_plan_name}
          </Text>
          {offer.amenities.length > 0 && <Text size="sm">{offer.amenities.join(" · ")}</Text>}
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
      {offer.conditions.length > 0 && (
        <Text component="div" c="dimmed" mt="xs">
          <Conditions lines={offer.conditions} size="xs" />
        </Text>
      )}
      {offer.problems.map((problem) => (
        <Text key={problem} size="sm" c="orange.8" mt="xs">
          {problem}{" "}
          {canSetPrices && offer.missing && (
            <Anchor component={Link} target="_blank" to={whereToEnter} size="sm">
              {t(offer.missing === "price" ? "prices.enterPrices" : "prices.enterCharge")}
            </Anchor>
          )}
        </Text>
      ))}
      {offer.full_price_for && (
        <Alert color="yellow" mt="sm" p="xs">
          {t("prices.fullPriceFor", { total: offer.full_price_for })}{" "}
          {canSetPrices && (
            <Anchor
              component={Link}
              // In a new tab: what is entered here stays.
              target="_blank"
              to={`${planPage}?tab=discounts`}
              size="sm"
            >
              {t("prices.setDiscount")}
            </Anchor>
          )}
        </Alert>
      )}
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
