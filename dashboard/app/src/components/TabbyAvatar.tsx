import { useState } from "react";
import { Cat } from "lucide-react";

interface TabbyImageProps {
  src: string;
  alt: string;
  className?: string;
  fallbackLabel?: string;
}

export function TabbyImage({
  src,
  alt,
  className = "",
  fallbackLabel = "Tabby",
}: TabbyImageProps) {
  const [failed, setFailed] = useState(false);

  if (failed) {
    return (
      <div
        className={`flex flex-col items-center justify-center bg-gradient-to-br from-[#FFF3DF] to-[#FFFDF9] text-[#B85A18] dark:from-[#2C2119] dark:to-[#1F1712] dark:text-[#F4A259] ${className}`}
        role="img"
        aria-label={alt}
      >
        <Cat className="h-8 w-8 stroke-[1.75]" aria-hidden="true" />
        <span className="mt-1.5 text-xs font-medium">{fallbackLabel}</span>
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className={className}
    />
  );
}
