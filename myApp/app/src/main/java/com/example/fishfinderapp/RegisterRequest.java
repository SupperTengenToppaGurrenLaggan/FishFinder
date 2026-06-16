package com.example.fishfinderapp;

public class RegisterRequest {
    private String name;
    private String phone;
    private String city;
    private String fish;

    public RegisterRequest(String name, String phone, String city, String fish) {
        this.name = name;
        this.phone = phone;
        this.city = city;
        this.fish = fish;
    }

    public String getName() {
        return name;
    }

    public String getPhone() {
        return phone;
    }

    public String getCity() {
        return city;
    }

    public String getFish() {
        return fish;
    }
}