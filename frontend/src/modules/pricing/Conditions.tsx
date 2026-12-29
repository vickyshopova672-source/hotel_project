import { Text } from "@mantine/core";

/** The conditions in words, as the server explains them. */
export function Conditions({ lines, size = "sm" }: { lines: string[]; size?: string }) {
  return lines.map((line) => (
    <Text key={line} size={size}>
      {line}
    </Text>
  ));
}
