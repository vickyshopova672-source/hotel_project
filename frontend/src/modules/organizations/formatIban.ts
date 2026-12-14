/** "BG80BNBG96611020345678" -> "BG80 BNBG 9661 1020 3456 78" */
export const formatIban = (iban: string) => iban.replace(/(.{4})(?=.)/g, "$1 ");
