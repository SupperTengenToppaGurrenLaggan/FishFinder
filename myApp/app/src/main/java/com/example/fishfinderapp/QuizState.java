package com.example.fishfinderapp;

public class QuizState {
    private final String region;
    private final String fish;

    public QuizState(String region, String fish) {
        this.region = region;
        this.fish = fish;
    }

    public String getRegion() {
        return region;
    }

    public String getFish() {
        return fish;
    }
}
