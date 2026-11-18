/** Money arrives from the API as a decimal string ("15.00"); format without float arithmetic. */
export function formatMoney(amount: string, currency: string): string {
  const [whole = "0", fraction = "00"] = amount.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${grouped}.${fraction.padEnd(2, "0")} ${currency}`;
}
