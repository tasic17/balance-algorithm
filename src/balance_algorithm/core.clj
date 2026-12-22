(ns balance-algorithm.core
  (:require [balance-algorithm.dependencies :as dependencies]))

(defn calculate-risk [dependency-score change-size]
  (/ (+ dependency-score change-size) 2.0))

(defn risk-level [risk]
  (cond
    (< risk 30) "Low"
    (< risk 60) "Medium"
    :else "High"))

(defn suggest-tests
  ([function-name] (suggest-tests function-name []))
  ([function-name affected]
   (into [(str "Verify the behavior of " function-name ".")]
         (map (fn [caller] (str "Verify behavior through " caller ".")))
         (distinct (remove #{function-name} affected)))))

(defn risk-recommendation [risk]
  (cond
    (< risk 30) "Basic testing is sufficient."
    (< risk 60) "Additional testing is recommended."
    :else "Thorough testing is required!"))

(defn- change-size-score [{:keys [added deleted old-lines new-lines]}]
  (* 100.0 (/ (+ added deleted) (+ old-lines new-lines))))

(defn- analyze-change [graph [function-name change-stats]]
  (let [affected (dependencies/affected-functions graph function-name)
        dependency-score (dependencies/dependency-score graph affected)
        change-size (change-size-score change-stats)]
    {:function-name function-name
     :affected affected
     :dependency-score dependency-score
     :change-size change-size
     :change-stats change-stats
     :risk (calculate-risk dependency-score change-size)}))

(defn- print-report [{:keys [function-name affected dependency-score change-size change-stats risk]}]
  (println "\nChanged function:" function-name)
  (println "Affected function count:" (count affected))
  (println "Dependency score:" (format "%.2f" dependency-score))
  (println "Added lines:" (:added change-stats))
  (println "Deleted lines:" (:deleted change-stats))
  (println "Function body lines (before / after):"
           (str (:old-lines change-stats) " / " (:new-lines change-stats)))
  (println "Change size score:" (format "%.2f" change-size))
  (println "Risk score:" (format "%.2f" risk))
  (println "Risk level:" (risk-level risk))

  (println "\nPotentially affected functions:")
  (if (seq affected)
    (doseq [function affected]
      (println "-" function))
    (println "None"))

  (println "\nSuggested checks:")
  (doseq [check (suggest-tests function-name affected)]
    (println "-" check))

  (println "\nRecommendation:")
  (println (risk-recommendation risk)))

(defn -main [& args]
  (when-not (and (= 2 (count args)) (= "--diff" (first args)))
    (throw (ex-info "Usage: lein run --diff project-directory" {})))
  (let [{:keys [graph change-stats files unresolved]} (dependencies/analyze-project (second args))
        reports (->> change-stats
                     (map (partial analyze-change graph))
                     (sort-by (juxt (comp - :risk) :function-name)))]
    (println "\n=== GAMECHANGE RADAR ===")
    (println "Parsed GDScript files:" files)
    (println "Unresolved calls or scopes:" (count unresolved))
    (if (seq reports)
      (doseq [report reports]
        (print-report report))
      (println "No changes detected in existing GDScript function bodies."))

    (when (seq unresolved)
      (println "\nUnresolved calls or scopes (excluded from the graph):")
      (doseq [{:keys [caller target line reason]} unresolved]
        (println "-" caller "line" line "->" target "-" reason)))))
