import { FlaskConical, Sparkles } from "lucide-preact";
import {
  formatBytes,
  recipeTotalBytes,
  shouldRenderRecipeSelector,
} from "../lib/logic";
import type { CommonAsset, RecipeEntry } from "../lib/types";

interface RecipeSelectorProps {
  recipes: RecipeEntry[];
  commonAssets: CommonAsset[];
  selectedId: string;
  onSelect: (id: string) => void;
}

export function RecipeSelector({
  recipes,
  commonAssets,
  selectedId,
  onSelect,
}: RecipeSelectorProps) {
  if (!shouldRenderRecipeSelector(recipes)) {
    return null;
  }

  return (
    <div class="grid sm:grid-cols-2 gap-2.5">
      {recipes.map((recipe) => {
        const active = recipe.id === selectedId;
        const sizeLabel = formatBytes(recipeTotalBytes(recipe, commonAssets));
        return (
          <button
            key={recipe.id}
            type="button"
            onClick={() => onSelect(recipe.id)}
            class={`text-left rounded-xl p-3.5 border transition-all ${
              active
                ? "border-amber-400 bg-amber-400/5 shadow-[0_0_0_1px_rgba(234,179,8,0.25)]"
                : "border-zinc-200 dark:border-zinc-800 hover:border-zinc-300 dark:hover:border-zinc-700"
            }`}
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-1.5 text-[13px] font-semibold">
                {recipe.is_experimental ? (
                  <FlaskConical class="w-4 h-4 text-amber-500 shrink-0" />
                ) : (
                  <Sparkles class="w-4 h-4 text-emerald-500 shrink-0" />
                )}
                <span>{recipe.name}</span>
              </div>
              {recipe.badge && (
                <span
                  class={`text-[10.5px] font-medium px-2 py-0.5 rounded-full ${
                    recipe.is_experimental
                      ? "bg-amber-500/15 text-amber-600 dark:text-amber-400"
                      : "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                  }`}
                >
                  {recipe.badge}
                </span>
              )}
            </div>
            <p class="text-[11.5px] text-zinc-500 dark:text-zinc-400 mt-1.5 leading-relaxed">
              {recipe.short_description}
            </p>
            <div class="text-[11px] font-mono text-zinc-400 mt-2">
              {recipe.files.length} 个模型 · {sizeLabel}
            </div>
          </button>
        );
      })}
    </div>
  );
}
