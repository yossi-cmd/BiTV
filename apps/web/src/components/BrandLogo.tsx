type BrandLogoProps = {
  className?: string;
};

export function BrandWordmark({ className = "h-8 w-auto md:h-9" }: BrandLogoProps) {
  return (
    <img
      src="/brand/bitv-wordmark.png"
      alt="BiTV"
      className={className}
    />
  );
}

export function BrandMark({ className = "h-16 w-auto" }: BrandLogoProps) {
  return (
    <img
      src="/brand/bitv-b.png"
      alt="BiTV"
      className={className}
    />
  );
}
