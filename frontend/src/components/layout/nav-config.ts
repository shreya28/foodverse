import { BadgePercent, Clock3, Dna, Home, Microscope, PartyPopper, Receipt, Sparkles, UserRound, Wallet } from "lucide-react";

export const MODULES = [
  { href: "/discover", label: "24/7", full: "24/7 Discover", icon: Clock3, blurb: "What's open right now" },
  { href: "/crave-ai", label: "Crave AI", full: "Crave AI", icon: Sparkles, blurb: "Describe a craving" },
  { href: "/food-dna", label: "Food DNA", full: "Food DNA", icon: Dna, blurb: "Your taste profile" },
  { href: "/pocket", label: "Pocket", full: "Pocket", icon: Wallet, blurb: "Food budget" },
  { href: "/nutrilens", label: "NutriLens", full: "NutriLens", icon: Microscope, blurb: "Compare nutrition" },
  { href: "/last-call", label: "Last Call", full: "Last Call", icon: BadgePercent, blurb: "Surplus food deals" },
  { href: "/experiences", label: "Experiences", full: "Experiences", icon: PartyPopper, blurb: "Group plans" },
] as const;

export const MOBILE_TABS = [
  { href: "/", label: "Home", icon: Home },
  { href: "/discover", label: "24/7", icon: Clock3 },
  { href: "/crave-ai", label: "Crave AI", icon: Sparkles },
  { href: "/pocket", label: "Pocket", icon: Wallet },
] as const;

export const ACCOUNT_LINKS = [
  { href: "/orders", label: "Plans & saved", icon: Receipt },
  { href: "/profile", label: "Profile", icon: UserRound },
] as const;

export function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
