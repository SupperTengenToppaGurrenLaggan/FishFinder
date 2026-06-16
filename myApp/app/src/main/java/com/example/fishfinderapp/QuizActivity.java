package com.example.fishfinderapp;

import android.content.Intent;
import android.os.Bundle;
import android.widget.AutoCompleteTextView;
import android.widget.Button;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import java.util.ArrayList;
import java.util.List;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

public class QuizActivity extends AppCompatActivity {

    // ── Views ─────────────────────────────────────────────────────────────
    // Declared as AutoCompleteTextView (subclass of EditText).
    // All existing code that calls getText() / setText() on these fields
    // continues to work without any changes — AutoCompleteTextView inherits
    // every method from EditText.
    private AutoCompleteTextView regionInput, fishInput;

    private LocalDatabaseHelper databaseHelper;
    private boolean isOpeningResult;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_quiz);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.quizRoot);

        databaseHelper = new LocalDatabaseHelper(this);
        AppNavigator.setup(this);
        regionInput = findViewById(R.id.regionInput);
        fishInput   = findViewById(R.id.fishInput);
        Button nextButton = findViewById(R.id.nextButton);

        // ── Show full list whenever the field receives focus ──────────────
        // threshold(0) is not available via XML for the standard view, so we
        // set it programmatically.  showDropDown() is called on focus to make
        // the list appear even before the user types anything.
        regionInput.setThreshold(0);
        fishInput.setThreshold(0);

        regionInput.setOnFocusChangeListener((v, hasFocus) -> {
            if (hasFocus) regionInput.showDropDown();
        });
        fishInput.setOnFocusChangeListener((v, hasFocus) -> {
            if (hasFocus) fishInput.showDropDown();
        });

        // Also show on click (covers the case where the field already has focus)
        regionInput.setOnClickListener(v -> regionInput.showDropDown());
        fishInput.setOnClickListener(v   -> fishInput.showDropDown());

        // ── Load autocomplete options from backend ────────────────────────
        loadSearchOptions();

        // ── Existing logic — unchanged ────────────────────────────────────
        prefillLastQuiz();
        ClickGuard.setDebouncedClickListener(nextButton, this::openResult);
    }

    // ── Unchanged: search / navigation ────────────────────────────────────

    private void openResult() {
        if (isOpeningResult) {
            return;
        }
        String region = regionInput.getText().toString().trim();
        String fishName = fishInput.getText().toString().trim();

        if (region.isEmpty() || fishName.isEmpty()) {
            Toast.makeText(this, "Введите регион и рыбу", Toast.LENGTH_SHORT).show();
            return;
        }

        isOpeningResult = true;
        databaseHelper.saveQuiz(region, fishName);
        Intent intent = new Intent(QuizActivity.this, ResultActivity.class);
        intent.putExtra("region", region);
        intent.putExtra("fish", fishName);
        startActivity(intent);
    }

    @Override
    protected void onResume() {
        super.onResume();
        isOpeningResult = false;
    }

    private void prefillLastQuiz() {
        UserProfile profile = databaseHelper.getUser();
        if (profile != null) {
            regionInput.setText(profile.getCity());
            String favoriteFish = profile.getFavoriteFish();
            fishInput.setText(favoriteFish == null ? "" : favoriteFish);
        }
    }

    // ── Autocomplete loading ───────────────────────────────────────────────

    /**
     * Fetches region and fish options from the backend once when the screen
     * opens.  On success the adapters are attached to both fields.
     * On any failure a Toast is shown and both fields remain fully functional
     * as plain text inputs — the search button logic is not affected.
     */
    private void loadSearchOptions() {
        RetrofitClient.getApiService().getSearchOptions().enqueue(new Callback<SearchOptionsResponse>() {

            @Override
            public void onResponse(Call<SearchOptionsResponse> call, Response<SearchOptionsResponse> response) {
                if (!response.isSuccessful() || response.body() == null) {
                    showOptionsLoadError();
                    return;
                }

                SearchOptionsResponse body = response.body();

                List<SearchOptionItem> regions = body.getRegions();
                if (regions == null) regions = new ArrayList<>();

                List<SearchOptionItem> fish = body.getFish();
                if (fish == null) fish = new ArrayList<>();

                applyAdapters(regions, fish);
            }

            @Override
            public void onFailure(Call<SearchOptionsResponse> call, Throwable t) {
                showOptionsLoadError();
            }
        });
    }

    private void applyAdapters(List<SearchOptionItem> regions, List<SearchOptionItem> fish) {
        if (isFinishing() || isDestroyed()) return;

        SearchOptionsAdapter regionAdapter = new SearchOptionsAdapter(this, regions);
        regionInput.setAdapter(regionAdapter);

        SearchOptionsAdapter fishAdapter = new SearchOptionsAdapter(this, fish);
        fishInput.setAdapter(fishAdapter);
    }

    private void showOptionsLoadError() {
        if (isFinishing() || isDestroyed()) return;
        Toast.makeText(
                this,
                "Не удалось загрузить подсказки. Вы можете ввести значение вручную.",
                Toast.LENGTH_SHORT
        ).show();
    }
}
