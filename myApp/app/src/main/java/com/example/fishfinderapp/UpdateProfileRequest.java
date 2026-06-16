package com.example.fishfinderapp;

public class UpdateProfileRequest {
    private String user_id;
    private String name;
    private String city;
    private String fish;

    public UpdateProfileRequest(String user_id, String name, String city, String fish) {
        this.user_id = user_id;
        this.name = name;
        this.city = city;
        this.fish = fish;
    }

    public String getUser_id() { return user_id; }
    public String getName() { return name; }
    public String getCity() { return city; }
    public String getFish() { return fish; }
}
