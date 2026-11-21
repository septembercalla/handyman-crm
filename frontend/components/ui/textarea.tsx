"use client";
import * as React from "react";
import { cn } from "@/lib/utils";

const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.ComponentProps<"textarea">
>(({ className, onInput, ...props }, forwardedRef) => {
  const local = React.useRef<HTMLTextAreaElement>(null);
  React.useImperativeHandle(forwardedRef, () => local.current!);
  const resize = React.useCallback(() => {
    const node = local.current;
    if (!node) return;
    const minimum = Math.max(
      76,
      parseFloat(getComputedStyle(node).minHeight) || 76,
    );
    const maximum = Math.max(minimum, Math.min(520, window.innerHeight * 0.55));
    node.style.height = "auto";
    const height = Math.min(maximum, Math.max(minimum, node.scrollHeight + 2));
    node.style.height = `${height}px`;
    node.style.overflowY = node.scrollHeight > height ? "auto" : "hidden";
  }, []);
  React.useLayoutEffect(() => {
    resize();
  });
  React.useEffect(() => {
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, [resize]);
  return (
    <textarea
      ref={local}
      className={cn(
        "block min-h-[76px] w-full min-w-0 resize-none rounded-[6px] border border-line bg-surface px-2.5 py-2 text-[13px] leading-5 text-ink",
        "placeholder:text-ink-muted/70 focus:border-brand focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-brand aria-[invalid=true]:border-danger",
        className,
      )}
      {...props}
      onInput={(event) => {
        resize();
        onInput?.(event);
      }}
    />
  );
});
Textarea.displayName = "Textarea";
export { Textarea };
