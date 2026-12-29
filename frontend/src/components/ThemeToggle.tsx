import { useTheme } from "../theme";
import { IconMoon, IconSun } from "./Icons";

// One button for light and dark mode. Shows the icon of the mode you would switch TO.
export default function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const dark = theme === "dark";
  const label = dark ? "Switch to light mode" : "Switch to dark mode";
  return (
    <button type="button" className="secondary theme-toggle" onClick={toggle} aria-label={label} title={label}>
      {dark ? <IconSun /> : <IconMoon />}
    </button>
  );
}
