"use client";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
export function quoNumber(phone: string) {
  let number = phone.replace(/[^\d+]/g, "");
  if (/^\d{10}$/.test(number)) number = "+1" + number;
  else if (/^1\d{10}$/.test(number)) number = "+" + number;
  return /^\+\d{8,15}$/.test(number) ? number : null;
}
export function LeadCommunication({ phone }: { phone: string }) {
  const number = quoNumber(phone);
  return (
    <>
      <Button asChild size="sm" variant="outline">
        <a
          href={
            number
              ? `openphone://dial?number=${encodeURIComponent(number)}`
              : undefined
          }
          aria-disabled={!number}
          title="Open the Quo app with this number ready to call"
        >
          Call in Quo
        </a>
      </Button>
      <Button asChild size="sm" variant="outline">
        <a
          href={
            number
              ? `openphone://message?number=${encodeURIComponent(number)}`
              : undefined
          }
          aria-disabled={!number}
          title="Open the Quo conversation; send the message in Quo"
        >
          Text in Quo
        </a>
      </Button>
      <Button
        size="sm"
        variant="ghost"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(number ?? phone);
            toast.success(
              "Number copied. Paste it into Quo if the app did not open.",
            );
          } catch {
            toast.error(
              "Could not copy. Select and copy the phone number below.",
            );
          }
        }}
      >
        Copy number
      </Button>
      <span className="w-full text-xs text-ink-muted">
        Requires Quo (formerly OpenPhone) installed and signed in.
      </span>
    </>
  );
}
