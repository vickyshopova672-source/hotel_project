// Without characters that are easy to confuse when dictated (0/o, 1/l/i).
const ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789";

/** Random temporary password such as "k7wm-3xpa-hq9d-t4ce" (about 79 bits). */
export function generatePassword(): string {
  const random = crypto.getRandomValues(new Uint32Array(16));
  const characters = Array.from(random, (n) => ALPHABET[n % ALPHABET.length]).join("");
  return characters.match(/.{4}/g)!.join("-");
}
