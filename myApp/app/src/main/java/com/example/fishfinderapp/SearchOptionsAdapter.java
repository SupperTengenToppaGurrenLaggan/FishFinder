package com.example.fishfinderapp;

import android.content.Context;
import android.widget.ArrayAdapter;
import android.widget.Filter;

import androidx.annotation.NonNull;

import java.util.ArrayList;
import java.util.List;

/**
 * Custom ArrayAdapter for AutoCompleteTextView dropdowns.
 *
 * Behaviour:
 * - Keeps the full original list intact — never deletes items from it.
 * - When the query is empty (threshold = 0, field focused) → shows the full list.
 * - When the user types → filters case-insensitively by partial/substring match,
 *   trimming surrounding whitespace from the query before matching.
 * - No network calls; all filtering is done in memory from data loaded once at screen open.
 */
public class SearchOptionsAdapter extends ArrayAdapter<SearchOptionItem> {

    /** The complete, unmodified list from the server. */
    private final List<SearchOptionItem> allItems;

    /** The currently-visible (filtered) subset shown in the dropdown. */
    private List<SearchOptionItem> filteredItems;

    private final CustomFilter filter = new CustomFilter();

    public SearchOptionsAdapter(@NonNull Context context, @NonNull List<SearchOptionItem> items) {
        super(context, android.R.layout.simple_dropdown_item_1line, new ArrayList<>(items));
        this.allItems = new ArrayList<>(items);
        this.filteredItems = new ArrayList<>(items);
    }

    // ── ArrayAdapter overrides ─────────────────────────────────────────────

    @Override
    public int getCount() {
        return filteredItems.size();
    }

    @Override
    public SearchOptionItem getItem(int position) {
        return filteredItems.get(position);
    }

    @NonNull
    @Override
    public Filter getFilter() {
        return filter;
    }

    // ── Custom filter ──────────────────────────────────────────────────────

    private class CustomFilter extends Filter {

        @Override
        protected FilterResults performFiltering(CharSequence constraint) {
            FilterResults results = new FilterResults();
            String query = (constraint == null) ? "" : constraint.toString().trim().toLowerCase();

            List<SearchOptionItem> matched;
            if (query.isEmpty()) {
                // Empty query → full list (enables showing all on tap before any typing)
                matched = new ArrayList<>(allItems);
            } else {
                matched = new ArrayList<>();
                for (SearchOptionItem item : allItems) {
                    if (item == null) continue;
                    String name = item.getName().toLowerCase();
                    if (name.contains(query)) {
                        matched.add(item);
                    }
                }
            }

            results.values = matched;
            results.count = matched.size();
            return results;
        }

        @SuppressWarnings("unchecked")
        @Override
        protected void publishResults(CharSequence constraint, FilterResults results) {
            filteredItems = (List<SearchOptionItem>) results.values;
            if (results.count > 0) {
                notifyDataSetChanged();
            } else {
                notifyDataSetInvalidated();
            }
        }

        /** Called by AutoCompleteTextView to display the chosen item in the field. */
        @Override
        public CharSequence convertResultToString(Object resultValue) {
            if (resultValue instanceof SearchOptionItem) {
                return ((SearchOptionItem) resultValue).getName();
            }
            return super.convertResultToString(resultValue);
        }
    }
}
