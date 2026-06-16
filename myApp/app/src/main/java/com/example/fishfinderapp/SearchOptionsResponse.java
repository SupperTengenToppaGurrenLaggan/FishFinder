package com.example.fishfinderapp;

import com.google.gson.annotations.SerializedName;

import java.util.List;

/**
 * Response model for GET /search_options
 */
public class SearchOptionsResponse {

    @SerializedName("regions")
    private List<SearchOptionItem> regions;

    @SerializedName("fish")
    private List<SearchOptionItem> fish;

    public List<SearchOptionItem> getRegions() {
        return regions;
    }

    public List<SearchOptionItem> getFish() {
        return fish;
    }
}
