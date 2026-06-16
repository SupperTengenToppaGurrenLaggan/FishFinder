package com.example.fishfinderapp;

import java.util.List;

public class GearRecommendationsResponse {
    private boolean found;
    private String message;
    private List<GearItem> items;

    public boolean isFound() { return found; }
    public String getMessage() { return message; }
    public List<GearItem> getItems() { return items; }
}
