package com.example.fishfinderapp;

import java.util.ArrayList;
import java.util.List;

public class ActualPostsResponse {
    private boolean found;
    private String message;
    private List<ActualPostItem> posts;

    public boolean isFound() { return found; }
    public String getMessage() { return message; }
    public List<ActualPostItem> getPosts() { return posts == null ? new ArrayList<>() : posts; }
}
