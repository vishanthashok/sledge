import "@fontsource-variable/inter";
import "@fontsource/instrument-serif";
import "@fontsource/instrument-serif/400-italic.css";
import "@fontsource/jetbrains-mono";
import "./globals.css";
import "./filing.css";
import "./dashboard.css";

export const metadata = {title:"SLEDGE | Travis County",description:"Build a property tax protest with cited evidence."};
export default function Layout({children}:{children:React.ReactNode}){
  return <html lang="en"><body>{children}</body></html>
}
