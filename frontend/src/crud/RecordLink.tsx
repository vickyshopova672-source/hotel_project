import { Anchor } from "@mantine/core";
import { Link } from "react-router";

/** Name in a list that opens the page of the record. */
export function RecordLink({ to, children }: { to: string; children: string }) {
  return (
    <Anchor component={Link} to={to} fw={500} size="sm">
      {children}
    </Anchor>
  );
}
