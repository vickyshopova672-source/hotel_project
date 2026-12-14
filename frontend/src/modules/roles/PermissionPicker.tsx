import { Alert, Checkbox, Group, Input, Table } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { usePermissions } from "../../auth/permissions";
import { useErrorMessage } from "../../i18n/useErrorMessage";
import { useLabels } from "../../i18n/useLabels";
import { fetchPermissionCatalogue } from "./api";

interface PermissionPickerProps {
  value?: string[];
  error?: ReactNode;
  onChange: (value: string[]) => void;
}

/** One row per module. Any right in a module brings the right to view it. */
export function PermissionPicker({ value = [], error, onChange }: PermissionPickerProps) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const { label, permissionLabel } = useLabels();
  const can = usePermissions();
  const catalogue = useQuery({ queryKey: ["roles", "permissions"], queryFn: fetchPermissionCatalogue });

  const toggle = (code: string, module: string, checked: boolean) => {
    const viewCode = `${module}.view`;
    let next: string[];
    if (checked) next = [...new Set([...value, code, viewCode])];
    else if (code === viewCode) next = value.filter((c) => !c.startsWith(`${module}.`));
    else next = value.filter((c) => c !== code);
    onChange(next.sort());
  };

  return (
    <Input.Wrapper label={t("fields.permissions")} description={t("roles.permissionsHint")} error={error}>
      {catalogue.error && <Alert color="red">{errorMessage(catalogue.error)}</Alert>}
      <Table withTableBorder mt="xs">
        <Table.Tbody>
          {catalogue.data?.map(({ module, permissions }) => (
            <Table.Tr key={module}>
              <Table.Td>{label("permissionModules", module)}</Table.Td>
              <Table.Td>
                <Group>
                  {permissions.map((code) => (
                    <Checkbox
                      key={code}
                      aria-label={permissionLabel(code)}
                      label={label("permissionActions", code.slice(module.length + 1))}
                      checked={value.includes(code)}
                      disabled={!can(code)}
                      onChange={(event) => toggle(code, module, event.currentTarget.checked)}
                    />
                  ))}
                </Group>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Input.Wrapper>
  );
}
