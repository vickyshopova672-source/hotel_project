import { Select, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useLocalName } from "../nomenclatures/options";
import { fetchPolicies, policies } from "./api";
import { Conditions } from "./Conditions";

export function usePolicies(hotelId: string) {
  const { data = [] } = useQuery({
    queryKey: [policies.key, "options", hotelId],
    queryFn: () => fetchPolicies(hotelId),
  });
  return data;
}

interface PolicySelectProps {
  hotelId: string;
  label: string;
  description?: string;
  /** What the empty choice means. */
  usual: string;
  /** Shown below while the usual one is chosen. */
  usualConditions?: string[];
  value?: string;
  onChange?: (value: string) => void;
  error?: ReactNode;
  disabled?: boolean;
}

/** A policy with its conditions below. "" is the usual one. */
export function PolicySelect(props: PolicySelectProps) {
  const { t } = useTranslation();
  const localName = useLocalName();
  const { hotelId, usual, usualConditions = [], value = "", onChange, ...input } = props;
  const records = usePolicies(hotelId);
  const lines = value ? (records.find(({ id }) => id === value)?.description ?? []) : usualConditions;
  return (
    <div>
      <Select
        {...input}
        allowDeselect={false}
        value={value}
        onChange={(next) => onChange?.(next ?? "")}
        data={[
          { value: "", label: usual },
          ...records
            .filter((policy) => policy.is_active || policy.id === value)
            .map((policy) => ({ value: policy.id, label: localName(policy) })),
        ]}
      />
      {lines.length > 0 && (
        <Text component="div" c="dimmed" mt={4} aria-label={t("policies.conditions")}>
          <Conditions lines={lines} size="xs" />
        </Text>
      )}
    </div>
  );
}
