(ns balance-algorithm.core
  (:require [balance-algorithm.dependencies :as dependencies]
            [clojure.string :as str]))

(defn calculate-risk [dependencies criticality change-size]
  (+ (* dependencies 0.4)
     (* criticality 0.4)
     (* change-size 0.2)))

(defn risk-level [risk]
  (cond
    (< risk 30) "Low"
    (< risk 60) "Medium"
    :else "High"))

(defn suggest-tests [function-name]
  (let [function-name (last (str/split function-name #"::"))]
    (cond
      (= function-name "move_enemy")
      ["Check enemy speed"
       "Check collisions with walls"
       "Check movement around obstacles"]

      (= function-name "attack_player")
      ["Check enemy attacks"
       "Check player health reduction"]

      (= function-name "spawn_wave")
      ["Check enemy spawning"
       "Check wave completion"]

      :else
      ["Manually test the changed function"])))

(defn risk-recommendation [risk]
  (cond
    (< risk 30) "Basic testing is sufficient."
    (< risk 60) "Additional testing is recommended."
    :else "Thorough testing is required!"))

(defn parse-score [value]
  (let [score (parse-double value)]
    (when-not (and score (Double/isFinite score) (<= 0 score 100))
      (throw (ex-info "Scores must be numbers between 0 and 100."
                      {:value value})))
    score))

(defn -main [& args]
  (when-not (#{0 4} (count args))
    (throw (ex-info "Usage: lein run [project-directory function-name criticality change-size]"
                    {})))
  (let [[path function-name criticality change-size]
        (if (seq args)
          args
          ["examples/godot" "enemy.gd::move_enemy" "70" "50"])
        criticality (parse-score criticality)
        change-size (parse-score change-size)
        analysis (dependencies/analyze-project path)
        graph (:graph analysis)
        affected (dependencies/affected-functions graph function-name)
        score (dependencies/dependency-score graph affected)
        risk (calculate-risk score criticality change-size)
        tests (suggest-tests function-name)]

    (println "\n=== GAMECHANGE RADAR ===")
    (println "Changed function:" function-name)
    (println "Parsed GDScript files:" (:files analysis))
    (println "Unresolved calls or scopes:" (count (:unresolved analysis)))
    (println "Affected function count:" (count affected))
    (println "Dependency score:" score)
    (println "Risk score:" risk)
    (println "Risk level:" (risk-level risk))

    (println "\nPotentially affected functions:")
    (if (seq affected)
      (doseq [function affected]
        (println "-" function))
      (println "None"))

    (println "\nSuggested tests:")
    (doseq [test tests]
      (println "-" test))

    (println "\nRecommendation:")
    (println (risk-recommendation risk))

    (when (seq (:unresolved analysis))
      (println "\nUnresolved calls or scopes (excluded from the graph):")
      (doseq [{:keys [caller target line reason]} (:unresolved analysis)]
        (println "-" caller "line" line "->" target "-" reason)))))
