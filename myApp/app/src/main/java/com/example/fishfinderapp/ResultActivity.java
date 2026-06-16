package com.example.fishfinderapp;

import android.app.DatePickerDialog;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.method.LinkMovementMethod;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.ProgressBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;
import org.osmdroid.tileprovider.tilesource.TileSourceFactory;

import androidx.appcompat.app.AppCompatActivity;
import org.osmdroid.util.GeoPoint;
import org.osmdroid.views.MapView;
import org.osmdroid.views.overlay.Marker;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.Request;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

public class ResultActivity extends AppCompatActivity {

    private ProgressBar progressBar;
    private TextView tvStatus;
    private View contentContainer;
    private LocalDatabaseHelper databaseHelper;

    private TextView tvRegion;
    private TextView tvFish;
    private TextView tvTitle;
    private TextView tvSummary;
    private TextView tvPlace;
    private TextView tvBait;
    private TextView tvBite;
    private TextView tvRecommendation;
    private TextView tvSource;
    private TextView tvDate;
    private TextView tvLink;
    private TextView tvFullText;
    private TextView tvMapStatus;
    private TextView tvFilterDescription;
    private TextView tvDateFilter;
    private Button dateFilterButton;
    private Button clearDateButton;
    private Button openSearchButton;
    private View noResultActions;
    private Spinner statusFilterSpinner;
    private MapView mapView;

    private String currentRegion;
    private String currentFish;
    private String currentStatusFilter = "active";
    private String currentTargetDate = "";

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService mapExecutor = Executors.newSingleThreadExecutor();
    private final OkHttpClient nominatimClient = new OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .build();

    private final String[] filterLabels = new String[]{
            "Только свежие",
            "Архивные отчёты",
            "Только устаревшие",
            "Все посты"
    };

    private final String[] filterValues = new String[]{
            "active",
            "archive",
            "expired",
            "all"
    };

    private final String[] filterDescriptions = new String[]{
            "По умолчанию показываем только свежие посты, чтобы не уводить пользователя в устаревшие данные.",
            "Если свежих нет, можно проверить ближайшие архивные отчёты.",
            "Показываем старые посты с предупреждением, что информация может быть неактуальна.",
            "Показываем любой найденный пост: свежий, архивный или устаревший."
    };

    private int selectedFilterIndex = 0;
    private boolean filterReady = false;
    private boolean isLoading;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_result);
        UiInsetsHelper.applyEdgeToEdge(this, R.id.resultRoot);

        databaseHelper = new LocalDatabaseHelper(this);
        progressBar = findViewById(R.id.progressBar);
        tvStatus = findViewById(R.id.tvStatus);
        contentContainer = findViewById(R.id.contentContainer);

        tvRegion = findViewById(R.id.tvRegion);
        tvFish = findViewById(R.id.tvFish);
        tvTitle = findViewById(R.id.tvTitle);
        tvSummary = findViewById(R.id.tvSummary);
        tvPlace = findViewById(R.id.tvPlace);
        tvBait = findViewById(R.id.tvBait);
        tvBite = findViewById(R.id.tvBite);
        tvRecommendation = findViewById(R.id.tvRecommendation);
        tvSource = findViewById(R.id.tvSource);
        tvDate = findViewById(R.id.tvDate);
        tvLink = findViewById(R.id.tvLink);
        tvFullText = findViewById(R.id.tvFullText);
        tvMapStatus = findViewById(R.id.tvMapStatus);
        tvFilterDescription = findViewById(R.id.tvFilterDescription);
        tvDateFilter = findViewById(R.id.tvDateFilter);
        dateFilterButton = findViewById(R.id.dateFilterButton);
        clearDateButton = findViewById(R.id.clearDateButton);
        noResultActions = findViewById(R.id.noResultActions);
        openSearchButton = findViewById(R.id.openSearchButton);
        statusFilterSpinner = findViewById(R.id.statusFilterSpinner);
        mapView = findViewById(R.id.mapView);
        setupOpenStreetMap();

        AppNavigator.setup(this);
        tvLink.setMovementMethod(LinkMovementMethod.getInstance());
        setupDateFilter();
        setupStatusFilterSpinner();

        String region = getIntent().getStringExtra("region");
        String fish = getIntent().getStringExtra("fish");

        if (isEmpty(region) || isEmpty(fish)) {
            QuizState lastQuiz = databaseHelper.getLastQuiz();
            if (lastQuiz != null) {
                region = lastQuiz.getRegion();
                fish = lastQuiz.getFish();
            }
        }

        if (isEmpty(region) || isEmpty(fish)) {
            showError("Не переданы данные квиза");
            return;
        }

        currentRegion = region;
        currentFish = fish;

        databaseHelper.saveQuiz(region, fish);
        loadFishingInfo(region, fish, currentStatusFilter);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (mapView != null) {
            mapView.onResume();
        }
    }

    @Override
    protected void onPause() {
        if (mapView != null) {
            mapView.onPause();
        }
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        mapExecutor.shutdownNow();
        super.onDestroy();
    }

    private void loadFishingInfo(String region, String fish, String statusFilter) {
        currentRegion = region;
        currentFish = fish;
        currentStatusFilter = statusFilter;
        updateFilterDescription();

        if (isLoading) {
            return;
        }
        setLoadingState(true);

        boolean canUseCache = "active".equals(statusFilter);
        FishingInfoResponse cachedResult = canUseCache ? databaseHelper.getFishingResult(region, fish) : null;
        if (cachedResult != null && cachedResult.isFound()) {
            renderResult(cachedResult);
            tvStatus.setVisibility(View.VISIBLE);
            tvStatus.setText("Показаны сохранённые данные. Обновляем информацию...");
        } else {
            progressBar.setVisibility(View.VISIBLE);
            tvStatus.setVisibility(View.VISIBLE);
            contentContainer.setVisibility(View.GONE);
            noResultActions.setVisibility(View.GONE);
            tvStatus.setText("Ищем посты: " + getStatusFilterLabel(statusFilter) + getDateSuffix());
        }

        ApiService apiService = RetrofitClient.getApiService();
        apiService.getFishingInfo(new FishingInfoRequest(region, fish, statusFilter, currentTargetDate)).enqueue(new Callback<FishingInfoResponse>() {
            @Override
            public void onResponse(Call<FishingInfoResponse> call, Response<FishingInfoResponse> response) {
                setLoadingState(false);
                progressBar.setVisibility(View.GONE);

                if (!response.isSuccessful() || response.body() == null) {
                    if (cachedResult == null) {
                        showError("Ошибка сервера");
                    } else {
                        tvStatus.setText("Сеть недоступна. Показан сохранённый результат.");
                    }
                    return;
                }

                FishingInfoResponse result = response.body();
                if (!result.isFound()) {
                    if (cachedResult == null) {
                        showError(result.getMessage() != null ? fixText(result.getMessage()) : "Ничего не найдено");
                        noResultActions.setVisibility(View.VISIBLE);
                    } else {
                        tvStatus.setText("Новых данных нет. Показан сохранённый результат.");
                    }
                    return;
                }

                databaseHelper.saveQuiz(region, fish);
                if ("active".equals(statusFilter)) {
                    databaseHelper.saveFishingResult(result);
                }
                renderResult(result);
                tvStatus.setVisibility(View.GONE);
            }

            @Override
            public void onFailure(Call<FishingInfoResponse> call, Throwable t) {
                setLoadingState(false);
                progressBar.setVisibility(View.GONE);
                if (cachedResult != null) {
                    tvStatus.setVisibility(View.VISIBLE);
                    tvStatus.setText("Бот/backend недоступен. Показан сохранённый результат.");
                } else {
                    showError(buildRequestErrorMessage(t));
                    noResultActions.setVisibility(View.VISIBLE);
                    Toast.makeText(ResultActivity.this, "Проверьте подключение к сети и доступность backend", Toast.LENGTH_LONG).show();
                }
            }
        });
    }

    private void setupDateFilter() {
        updateDateLabel();
        ClickGuard.setDebouncedClickListener(dateFilterButton, () -> {
            if (isLoading) {
                return;
            }
            Calendar calendar = Calendar.getInstance();
            new DatePickerDialog(this, (view, year, month, dayOfMonth) -> {
                Calendar picked = Calendar.getInstance();
                picked.set(year, month, dayOfMonth);
                currentTargetDate = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(picked.getTime());
                updateDateLabel();
                if (!isEmpty(currentRegion) && !isEmpty(currentFish)) {
                    loadFishingInfo(currentRegion, currentFish, currentStatusFilter);
                }
            }, calendar.get(Calendar.YEAR), calendar.get(Calendar.MONTH), calendar.get(Calendar.DAY_OF_MONTH)).show();
        });
        ClickGuard.setDebouncedClickListener(clearDateButton, () -> {
            if (isLoading) {
                return;
            }
            currentTargetDate = "";
            updateDateLabel();
            if (!isEmpty(currentRegion) && !isEmpty(currentFish)) {
                loadFishingInfo(currentRegion, currentFish, currentStatusFilter);
            }
        });
        ClickGuard.setDebouncedClickListener(openSearchButton, () -> {
            android.content.Intent intent = new android.content.Intent(this, QuizActivity.class);
            intent.addFlags(android.content.Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP);
            startActivity(intent);
        });
    }

    private void updateDateLabel() {
        if (tvDateFilter == null) return;
        tvDateFilter.setText(isEmpty(currentTargetDate) ? "Дата: любая" : "Дата: " + currentTargetDate);
    }

    private String getDateSuffix() {
        return isEmpty(currentTargetDate) ? "" : " за " + currentTargetDate;
    }

    private void setupStatusFilterSpinner() {
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, R.layout.item_filter_spinner, filterLabels);
        adapter.setDropDownViewResource(R.layout.item_filter_dropdown);
        statusFilterSpinner.setAdapter(adapter);
        statusFilterSpinner.setSelection(selectedFilterIndex);

        statusFilterSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                if (position < 0 || position >= filterValues.length) {
                    position = 0;
                }

                boolean filterChanged = position != selectedFilterIndex;
                selectedFilterIndex = position;
                currentStatusFilter = filterValues[position];
                updateFilterDescription();

                if (isLoading) {
                    return;
                }
                if (filterReady && filterChanged && !isEmpty(currentRegion) && !isEmpty(currentFish)) {
                    loadFishingInfo(currentRegion, currentFish, currentStatusFilter);
                }
                filterReady = true;
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
                selectedFilterIndex = 0;
                currentStatusFilter = filterValues[selectedFilterIndex];
                updateFilterDescription();
            }
        });
    }
    private String getStatusFilterLabel(String value) {
        if ("active".equals(value)) return "только свежие";
        if ("archive".equals(value)) return "архивные отчёты";
        if ("expired".equals(value)) return "только устаревшие";
        if ("all".equals(value)) return "все посты";
        return "только свежие";
    }

    private void updateFilterDescription() {
        if (tvFilterDescription == null) return;

        if (selectedFilterIndex < 0 || selectedFilterIndex >= filterDescriptions.length) {
            selectedFilterIndex = 0;
        }

        tvFilterDescription.setText(filterDescriptions[selectedFilterIndex]);
    }

    private void renderResult(FishingInfoResponse result) {
        noResultActions.setVisibility(View.GONE);
        contentContainer.setVisibility(View.VISIBLE);
        tvRegion.setText(safe(result.getRegion()));
        tvFish.setText(safe(result.getFish()));
        tvTitle.setText(safe(result.getTitle()));
        tvSummary.setText(safe(result.getSummary()));
        tvPlace.setText(safe(result.getPlace()));
        tvBait.setText(safe(result.getBait()));
        tvBite.setText(safe(result.getBite()));
        tvRecommendation.setText(safe(result.getRecommendation()));
        tvSource.setText(safe(result.getSource_channel()));
        tvDate.setText(buildDateInfo(result));
        tvLink.setText(safe(result.getLink()));
        tvFullText.setText(safe(result.getFull_text()));
        showFishingPlaceOnMap(result);
    }


    private String buildDateInfo(FishingInfoResponse result) {
        StringBuilder builder = new StringBuilder();

        String publishedDate = result.getPublished_date();
        if (isEmpty(publishedDate)) {
            publishedDate = result.getDate();
        }

        builder.append("Опубликовано: ").append(safe(publishedDate));

        if (!isEmpty(result.getCatch_date())) {
            builder.append("\nДата улова: ").append(safe(result.getCatch_date()));
        }

        if (!isEmpty(result.getFreshness_status())) {
            String status = result.getFreshness_status();
            if ("active".equals(status)) {
                status = "актуальный";
            } else if ("archive".equals(status)) {
                status = "архивный";
            } else if ("expired".equals(status)) {
                status = "устаревший";
            }
            builder.append("\nСтатус: ").append(status);
        }

        if (!isEmpty(result.getRelevance_note())) {
            builder.append("\n").append(safe(result.getRelevance_note()));
        }

        return builder.toString();
    }

    private void setupOpenStreetMap() {
        if (mapView == null) return;

        mapView.setTileSource(TileSourceFactory.MAPNIK);
        mapView.setMultiTouchControls(true);
        mapView.setUseDataConnection(true);
        mapView.setBuiltInZoomControls(false);
        mapView.setTilesScaledToDpi(true);
        mapView.getController().setZoom(8.0);
        mapView.onResume();
        mapView.invalidate();
    }

        private void showFishingPlaceOnMap(FishingInfoResponse result) {
        if (hasValidCoordinates(result.getLatitude(), result.getLongitude())) {
            GeoPoint point = new GeoPoint(result.getLatitude(), result.getLongitude());
            String region = safeOrEmpty(result.getRegion());
            String place = safeOrEmpty(result.getLocation_raw());
            if (isEmpty(place)) {
                place = safeOrEmpty(result.getPlace());
            }
            MapSearchParams directParams = new MapSearchParams(
                    "",
                    region,
                    place,
                    resolveZoomForLocationType(result.getLocation_type())
            );
            renderMapPoint(point, directParams);
            updateMapStatusFromConfidence(place, safeOrEmpty(result.getLocation_confidence()), true);
            return;
        }
        MapSearchParams params = buildMapSearchParams(result);
        if (params == null) {
            showMapError("Точная точка на карте не найдена");
            return;
        }
        tvMapStatus.setText("Ищем место на карте: " + params.query);
        mapExecutor.execute(() -> {
            try {
                GeoPoint point = geocodeWithNominatim(params.query);
                mainHandler.post(() -> {
                    if (point == null) {
                        showMapError("Точная точка на карте не найдена");
                    } else {
                        renderMapPoint(point, params);
                    }
                });
            } catch (java.net.UnknownHostException e) {
                mainHandler.post(() -> showMapError("Нет подключения к интернету. Карта недоступна."));
            } catch (java.io.IOException e) {
                mainHandler.post(() -> showMapError("Нет подключения к интернету. Карта недоступна."));
            } catch (Exception e) {
                mainHandler.post(() -> showMapError("Не удалось определить координаты"));
            }
        });
    }

        private MapSearchParams buildMapSearchParams(FishingInfoResponse result) {
        String locationNormalized = safeOrEmpty(result.getLocation_normalized());
        String locationType = safeOrEmpty(result.getLocation_type()).toLowerCase(Locale.ROOT);
        String region = safeOrEmpty(result.getRegion());
        String place = safeOrEmpty(result.getLocation_raw());
        if (isEmpty(place)) {
            place = safeOrEmpty(result.getPlace());
        }
        if (!isEmpty(locationNormalized)) {
            return new MapSearchParams(
                    locationNormalized.trim(),
                    region.trim(),
                    place.trim(),
                    resolveZoomForLocationType(locationType)
            );
        }
        if ("area".equals(locationType) && !isEmpty(region)) {
            return new MapSearchParams(
                    "Russia, " + region.trim(),
                    region.trim(),
                    "",
                    8.0
            );
        }
        return null;
    }

    private boolean hasValidCoordinates(Double latitude, Double longitude) {
        if (latitude == null || longitude == null) {
            return false;
        }
        return latitude >= -90 && latitude <= 90 && longitude >= -180 && longitude <= 180;
    }

    private double resolveZoomForLocationType(String locationType) {
        if (isEmpty(locationType)) {
            return 13.0;
        }
        String value = locationType.trim().toLowerCase(Locale.ROOT);
        if ("area".equals(value)) {
            return 8.0;
        }
        if ("city".equals(value)) {
            return 11.0;
        }
        return 13.0;
    }

    private GeoPoint geocodeWithNominatim(String query) throws Exception {
        String encodedQuery = URLEncoder.encode(query, StandardCharsets.UTF_8.name());
        String urlString = "https://nominatim.openstreetmap.org/search?format=json&q="
                + encodedQuery + "&limit=1";

        Request request = new Request.Builder()
                .url(urlString)
                .header("User-Agent", getPackageName())
                .build();

        try (okhttp3.Response response = nominatimClient.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new java.io.IOException("Nominatim error code " + response.code());
            }

            String body = response.body() != null ? response.body().string() : "";
            JSONArray results = new JSONArray(body);
            if (results.length() == 0) {
                return null;
            }

            JSONObject first = results.getJSONObject(0);
            if (!first.has("lat") || !first.has("lon")) {
                throw new IllegalStateException("Nominatim response has no coordinates");
            }

            double latitude = Double.parseDouble(first.getString("lat"));
            double longitude = Double.parseDouble(first.getString("lon"));
            return new GeoPoint(latitude, longitude);
        }
    }

        private void renderMapPoint(GeoPoint point, MapSearchParams params) {
        mapView.getOverlays().clear();
        Marker marker = new Marker(mapView);
        marker.setPosition(point);
        marker.setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM);
        marker.setTitle(params.region);
        if (!isEmpty(params.place)) {
            marker.setSubDescription(params.place);
        }
        marker.setIcon(androidx.core.content.ContextCompat.getDrawable(this, R.drawable.ic_map_pin));
        mapView.getController().setZoom(params.zoom);
        mapView.getController().setCenter(point);
        mapView.getOverlays().add(marker);
        mapView.invalidate();
        mapView.postInvalidate();
        String shownPlace = isEmpty(params.place) ? params.region : params.place;
        tvMapStatus.setText("Место показано на карте: " + shownPlace);
    }

    private void updateMapStatusFromConfidence(String place, String confidence, boolean fromApi) {
        String shownPlace = isEmpty(place) ? "выбранное место" : place;
        String source = fromApi ? "из API" : "через поиск";
        if ("exact".equalsIgnoreCase(confidence)) {
            tvMapStatus.setText("Точная точка на карте: " + shownPlace);
        } else if ("approximate".equalsIgnoreCase(confidence)) {
            tvMapStatus.setText("Примерная точка на карте: " + shownPlace + " (" + source + ")");
        } else if ("region_center".equalsIgnoreCase(confidence)) {
            tvMapStatus.setText("Показан центр региона: " + shownPlace);
        } else {
            tvMapStatus.setText("Место показано на карте: " + shownPlace);
        }
    }

    private void showMapError(String message) {
        if (tvMapStatus != null) {
            tvMapStatus.setText(message);
        }
        if (mapView != null) {
            mapView.getOverlays().clear();
            mapView.invalidate();
        }
    }

    private static class MapSearchParams {
        final String query;
        final String region;
        final String place;
        final double zoom;

        MapSearchParams(String query, String region, String place, double zoom) {
            this.query = query;
            this.region = region;
            this.place = place;
            this.zoom = zoom;
        }
    }

    private void showError(String message) {
        tvStatus.setVisibility(View.VISIBLE);
        contentContainer.setVisibility(View.GONE);
        tvStatus.setText(fixText(message) + "\nПоменяйте дату, режим или параметры поиска — результат обновится автоматически.");
    }

    private String safe(String value) {
        return isEmpty(value) ? "Не указано" : fixText(value);
    }

    private String safeOrEmpty(String value) {
        return isEmpty(value) ? "" : fixText(value);
    }

    private String fixText(String value) {
        return TextFixer.fix(value);
    }

    private void setLoadingState(boolean loading) {
        isLoading = loading;
        if (statusFilterSpinner != null) {
            statusFilterSpinner.setEnabled(!loading);
        }
        if (dateFilterButton != null) {
            dateFilterButton.setEnabled(!loading);
        }
        if (clearDateButton != null) {
            clearDateButton.setEnabled(!loading);
        }
        if (openSearchButton != null) {
            openSearchButton.setEnabled(!loading);
        }
    }

    private String buildRequestErrorMessage(Throwable throwable) {
        if (throwable instanceof java.net.UnknownHostException) {
            return "Нет подключения к интернету";
        }
        if (throwable instanceof java.net.SocketTimeoutException) {
            return "Сервер не ответил вовремя";
        }
        return "Сервис временно недоступен";
    }
    private boolean isEmpty(String value) {
        return value == null || value.trim().isEmpty();
    }
}





