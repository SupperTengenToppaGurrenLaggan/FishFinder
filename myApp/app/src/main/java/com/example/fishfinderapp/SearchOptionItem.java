package com.example.fishfinderapp;

import com.google.gson.annotations.SerializedName;

/**
 * A single item in the search options dropdown (region or fish species).
 */
public class SearchOptionItem {

    @SerializedName("id")
    private int id;

    @SerializedName("name")
    private String name;

    public SearchOptionItem(int id, String name) {
        this.id = id;
        this.name = name;
    }

    public int getId() {
        return id;
    }

    public String getName() {
        return name == null ? "" : name;
    }

    /** Used by ArrayAdapter to display text in the dropdown. */
    @Override
    public String toString() {
        return getName();
    }
}
