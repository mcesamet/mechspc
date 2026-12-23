import "@fontsource-variable/inter";
import "./style.css";
import "./developer.css";
export const metadata = { title: "mechspc · Materials workbench" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){var t;try{t=localStorage.getItem('mechspc-theme')}catch{}document.documentElement.dataset.theme=t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')})()`,
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
