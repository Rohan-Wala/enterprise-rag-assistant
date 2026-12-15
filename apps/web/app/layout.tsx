import "./globals.css";

export const metadata = {
  title: "Enterprise RAG Assistant",
  description: "Local development status for the Enterprise RAG Assistant stack.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
