"use client";

import { useState, type KeyboardEvent } from "react";
import { publicMediaUrl, type PublishedMediaAsset } from "@/lib/api";

export function NewsMediaGallery({ assets }: { assets: PublishedMediaAsset[] }) {
  const [activeIndex, setActiveIndex] = useState(0);
  if (assets.length === 0) return null;

  const active = assets[Math.min(activeIndex, assets.length - 1)];

  function move(delta: -1 | 1) {
    setActiveIndex((current) => Math.min(assets.length - 1, Math.max(0, current + delta)));
  }

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "ArrowLeft" && activeIndex > 0) {
      event.preventDefault();
      move(-1);
    } else if (event.key === "ArrowRight" && activeIndex < assets.length - 1) {
      event.preventDefault();
      move(1);
    } else if (event.key === "Home") {
      event.preventDefault();
      setActiveIndex(0);
    } else if (event.key === "End") {
      event.preventDefault();
      setActiveIndex(assets.length - 1);
    }
  }

  return (
    <section
      className="news-media-gallery"
      aria-label="گالری تصاویر خبر"
      aria-roledescription="گالری"
      tabIndex={0}
      onKeyDown={handleKeyDown}
    >
      <div className="news-media-gallery-stage">
        <figure>
          <img
            src={publicMediaUrl(active.media_url)}
            alt={active.alt_text ?? active.title}
            loading={activeIndex === 0 ? "eager" : "lazy"}
          />
          {(active.caption || active.attribution) && (
            <figcaption>
              {active.caption && <span>{active.caption}</span>}
              {active.attribution && <small>{active.attribution}</small>}
            </figcaption>
          )}
        </figure>
      </div>

      {assets.length > 1 && (
        <>
          <div className="news-media-gallery-controls">
            <button
              type="button"
              onClick={() => move(-1)}
              disabled={activeIndex === 0}
              aria-label="تصویر قبلی"
            >
              تصویر قبلی
            </button>
            <span aria-live="polite" aria-atomic="true">
              تصویر {activeIndex + 1} از {assets.length}
            </span>
            <button
              type="button"
              onClick={() => move(1)}
              disabled={activeIndex === assets.length - 1}
              aria-label="تصویر بعدی"
            >
              تصویر بعدی
            </button>
          </div>
          <div className="news-media-gallery-thumbnails" role="group" aria-label="انتخاب تصویر">
            {assets.map((asset, index) => (
              <button
                type="button"
                key={asset.id}
                aria-label={"نمایش تصویر " + (index + 1) + ": " + asset.title}
                aria-pressed={index === activeIndex}
                onClick={() => setActiveIndex(index)}
              >
                <img
                  src={publicMediaUrl(asset.media_url)}
                  alt=""
                  loading="lazy"
                />
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
