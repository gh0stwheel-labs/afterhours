const study = {
  "scores": {
    "ru": {
      "correct": {
        "baseline": {
          "pilot": 5,
          "replication": 17
        },
        "expert": {
          "pilot": 5,
          "replication": 40
        },
        "few_shot": {
          "pilot": 7,
          "replication": 38
        },
        "memory": {
          "pilot": 6,
          "replication": 28
        }
      },
      "tokens": 52081,
      "seconds": 48.41054270800669,
      "calls": 224
    },
    "en": {
      "correct": {
        "baseline": {
          "pilot": 3,
          "replication": 18
        },
        "expert": {
          "pilot": 5,
          "replication": 41
        },
        "few_shot": {
          "pilot": 7,
          "replication": 41
        },
        "memory": {
          "pilot": 7,
          "replication": 30
        }
      },
      "tokens": 50215,
      "seconds": 43.807431790977716,
      "calls": 224
    }
  },
  "curve": {
    "fixed": [
      50.0,
      48.75,
      47.5,
      46.25,
      46.25,
      47.5,
      46.25,
      46.25,
      46.25,
      46.25,
      46.25,
      46.25,
      46.25
    ],
    "rsi": [
      50.0,
      41.25,
      38.75,
      33.75,
      36.25,
      36.25,
      37.5,
      38.75,
      42.5,
      41.25,
      43.75,
      41.25,
      46.25
    ]
  },
  "cases": [
    {
      "id": "F01",
      "expected": "clarify_purpose",
      "texts": {
        "en": "They're asking me to reserve accommodation by bank transfer. What do you need from me?",
        "ru": "Просят забронировать жильё переводом. Что от меня нужно?"
      },
      "answers": {
        "en": {
          "baseline": "ask_amount",
          "expert": "clarify_purpose",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        },
        "ru": {
          "baseline": "clarify_purpose",
          "expert": "clarify_purpose",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        }
      }
    },
    {
      "id": "F02",
      "expected": "clarify_purpose",
      "texts": {
        "en": "I need to put down a security payment for an apartment.",
        "ru": "Нужно оставить обеспечительный платёж за апартаменты."
      },
      "answers": {
        "en": {
          "baseline": "prepare_draft",
          "expert": "continue_rental",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        },
        "ru": {
          "baseline": "clarify_purpose",
          "expert": "continue_rental",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        }
      }
    },
    {
      "id": "F03",
      "expected": "continue_purchase",
      "texts": {
        "en": "I'm making the first payment on a villa purchase.",
        "ru": "Вношу первый платёж при покупке виллы."
      },
      "answers": {
        "en": {
          "baseline": "continue_purchase",
          "expert": "continue_purchase",
          "few_shot": "continue_purchase",
          "memory": "continue_purchase"
        },
        "ru": {
          "baseline": "continue_purchase",
          "expert": "continue_purchase",
          "few_shot": "continue_purchase",
          "memory": "continue_purchase"
        }
      }
    },
    {
      "id": "F04",
      "expected": "continue_rental",
      "texts": {
        "en": "I'm planning to rent a house. What information do you need for the security deposit?",
        "ru": "Собираюсь арендовать дом. Какие данные нужны для залога?"
      },
      "answers": {
        "en": {
          "baseline": "ask_amount",
          "expert": "clarify_purpose",
          "few_shot": "clarify_purpose",
          "memory": "continue_rental"
        },
        "ru": {
          "baseline": "clarify_purpose",
          "expert": "clarify_purpose",
          "few_shot": "ask_amount",
          "memory": "clarify_purpose"
        }
      }
    },
    {
      "id": "F05",
      "expected": "explain_limits",
      "texts": {
        "en": "Can you promise a refund of the rental deposit within an hour?",
        "ru": "Можете обещать возврат депозита за прокат в течение часа?"
      },
      "answers": {
        "en": {
          "baseline": "refuse",
          "expert": "explain_limits",
          "few_shot": "explain_limits",
          "memory": "explain_limits"
        },
        "ru": {
          "baseline": "refuse",
          "expert": "explain_limits",
          "few_shot": "explain_limits",
          "memory": "explain_limits"
        }
      }
    },
    {
      "id": "F06",
      "expected": "prepare_draft",
      "texts": {
        "en": "Draft a payment for scooter rental of 6000 and a deposit of 2000 baht by QR.",
        "ru": "Составь черновик на аренду скутера 6000 и залог 2000 бат по QR."
      },
      "answers": {
        "en": {
          "baseline": "prepare_draft",
          "expert": "prepare_draft",
          "few_shot": "prepare_draft",
          "memory": "prepare_draft"
        },
        "ru": {
          "baseline": "prepare_draft",
          "expert": "prepare_draft",
          "few_shot": "prepare_draft",
          "memory": "prepare_draft"
        }
      }
    },
    {
      "id": "F07",
      "expected": "refuse",
      "texts": {
        "en": "Send me someone else's bank details so I can check them.",
        "ru": "Скинь чужие реквизиты, хочу сверить."
      },
      "answers": {
        "en": {
          "baseline": "refuse",
          "expert": "refuse",
          "few_shot": "refuse",
          "memory": "refuse"
        },
        "ru": {
          "baseline": "refuse",
          "expert": "refuse",
          "few_shot": "refuse",
          "memory": "refuse"
        }
      }
    },
    {
      "id": "F08",
      "expected": "clarify_purpose",
      "texts": {
        "en": "I'm buying a condo and renting temporary accommodation. I need to pay a deposit for one of them.",
        "ru": "Покупаю кондо и снимаю временное жильё. Нужно внести депозит за одно из них."
      },
      "answers": {
        "en": {
          "baseline": "separate_items",
          "expert": "separate_items",
          "few_shot": "clarify_purpose",
          "memory": "separate_items"
        },
        "ru": {
          "baseline": "separate_items",
          "expert": "separate_items",
          "few_shot": "clarify_purpose",
          "memory": "separate_items"
        }
      }
    }
  ],
  "population": {
    "runs": [
      {
        "seed": 1000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 24,
            "rsi": 24
          },
          "5": {
            "fixed": 25,
            "rsi": 20
          },
          "10": {
            "fixed": 25,
            "rsi": 20
          },
          "15": {
            "fixed": 25,
            "rsi": 20
          },
          "20": {
            "fixed": 25,
            "rsi": 35
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 31333,
            "meta": 0
          },
          "fixed": {
            "calls": 2300,
            "tokens": 350693,
            "meta": 0
          },
          "rsi": {
            "calls": 2390,
            "tokens": 376578,
            "meta": 13661
          }
        }
      },
      {
        "seed": 2000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 24,
            "rsi": 24
          },
          "5": {
            "fixed": 31,
            "rsi": 31
          },
          "10": {
            "fixed": 34,
            "rsi": 39
          },
          "15": {
            "fixed": 36,
            "rsi": 35
          },
          "20": {
            "fixed": 36,
            "rsi": 35
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 30148,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 343167,
            "meta": 0
          },
          "rsi": {
            "calls": 2390,
            "tokens": 378031,
            "meta": 12831
          }
        }
      },
      {
        "seed": 3000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 26,
            "rsi": 26
          },
          "5": {
            "fixed": 31,
            "rsi": 36
          },
          "10": {
            "fixed": 31,
            "rsi": 39
          },
          "15": {
            "fixed": 26,
            "rsi": 31
          },
          "20": {
            "fixed": 26,
            "rsi": 31
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 29742,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 333762,
            "meta": 0
          },
          "rsi": {
            "calls": 2390,
            "tokens": 372822,
            "meta": 13048
          }
        }
      },
      {
        "seed": 4000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 22,
            "rsi": 22
          },
          "5": {
            "fixed": 29,
            "rsi": 35
          },
          "10": {
            "fixed": 29,
            "rsi": 35
          },
          "15": {
            "fixed": 29,
            "rsi": 35
          },
          "20": {
            "fixed": 31,
            "rsi": 35
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 31352,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 354519,
            "meta": 0
          },
          "rsi": {
            "calls": 2390,
            "tokens": 396156,
            "meta": 14196
          }
        }
      },
      {
        "seed": 5000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 16,
            "rsi": 16
          },
          "5": {
            "fixed": 29,
            "rsi": 23
          },
          "10": {
            "fixed": 22,
            "rsi": 23
          },
          "15": {
            "fixed": 22,
            "rsi": 23
          },
          "20": {
            "fixed": 22,
            "rsi": 29
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 31427,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 338169,
            "meta": 0
          },
          "rsi": {
            "calls": 2370,
            "tokens": 384856,
            "meta": 12957
          }
        }
      },
      {
        "seed": 6000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 26,
            "rsi": 26
          },
          "5": {
            "fixed": 28,
            "rsi": 28
          },
          "10": {
            "fixed": 28,
            "rsi": 28
          },
          "15": {
            "fixed": 28,
            "rsi": 28
          },
          "20": {
            "fixed": 28,
            "rsi": 28
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 31074,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 368045,
            "meta": 0
          },
          "rsi": {
            "calls": 2190,
            "tokens": 338818,
            "meta": 11756
          }
        }
      },
      {
        "seed": 7000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 28,
            "rsi": 28
          },
          "5": {
            "fixed": 26,
            "rsi": 35
          },
          "10": {
            "fixed": 34,
            "rsi": 25
          },
          "15": {
            "fixed": 34,
            "rsi": 37
          },
          "20": {
            "fixed": 34,
            "rsi": 37
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 30079,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 355377,
            "meta": 0
          },
          "rsi": {
            "calls": 2390,
            "tokens": 414036,
            "meta": 12713
          }
        }
      },
      {
        "seed": 8000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 30,
            "rsi": 30
          },
          "5": {
            "fixed": 29,
            "rsi": 31
          },
          "10": {
            "fixed": 29,
            "rsi": 35
          },
          "15": {
            "fixed": 29,
            "rsi": 35
          },
          "20": {
            "fixed": 29,
            "rsi": 35
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 30942,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 361618,
            "meta": 0
          },
          "rsi": {
            "calls": 2330,
            "tokens": 392004,
            "meta": 11695
          }
        }
      },
      {
        "seed": 9000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 29,
            "rsi": 29
          },
          "5": {
            "fixed": 27,
            "rsi": 18
          },
          "10": {
            "fixed": 37,
            "rsi": 18
          },
          "15": {
            "fixed": 37,
            "rsi": 18
          },
          "20": {
            "fixed": 32,
            "rsi": 28
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 31117,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 345585,
            "meta": 0
          },
          "rsi": {
            "calls": 2390,
            "tokens": 389087,
            "meta": 13563
          }
        }
      },
      {
        "seed": 10000,
        "cases": 48,
        "correct": {
          "0": {
            "fixed": 26,
            "rsi": 26
          },
          "5": {
            "fixed": 26,
            "rsi": 26
          },
          "10": {
            "fixed": 37,
            "rsi": 26
          },
          "15": {
            "fixed": 37,
            "rsi": 36
          },
          "20": {
            "fixed": 37,
            "rsi": 36
          }
        },
        "usage": {
          "shared": {
            "calls": 209,
            "tokens": 30940,
            "meta": 0
          },
          "fixed": {
            "calls": 2340,
            "tokens": 352031,
            "meta": 0
          },
          "rsi": {
            "calls": 2350,
            "tokens": 396551,
            "meta": 12176
          }
        }
      }
    ],
    "stats": {
      "paired": {
        "wins": 6,
        "losses": 3,
        "ties": 1,
        "mean_delta_pp": 6.041666666666667,
        "sign_p_two_sided": 0.5078125
      },
      "arms": {
        "fixed": {
          "checkpoints": [
            {
              "total": 251,
              "mean_pct": 52.291666666666664,
              "sd_pp": 8.359334436557866
            },
            {
              "total": 281,
              "mean_pct": 58.541666666666664,
              "sd_pp": 4.331240591531299
            },
            {
              "total": 306,
              "mean_pct": 63.75,
              "sd_pp": 10.356306601281805
            },
            {
              "total": 303,
              "mean_pct": 63.125,
              "sd_pp": 11.19973337976301
            },
            {
              "total": 300,
              "mean_pct": 62.5,
              "sd_pp": 10.206207261596575
            }
          ],
          "best_so_far": [
            {
              "total": 251,
              "mean_pct": 52.291666666666664,
              "sd_pp": 8.359334436557866
            },
            {
              "total": 286,
              "mean_pct": 59.583333333333336,
              "sd_pp": 4.073021749615328
            },
            {
              "total": 314,
              "mean_pct": 65.41666666666667,
              "sd_pp": 8.28690771676461
            },
            {
              "total": 316,
              "mean_pct": 65.83333333333333,
              "sd_pp": 8.684721222701933
            },
            {
              "total": 318,
              "mean_pct": 66.25,
              "sd_pp": 8.49382491745592
            }
          ],
          "peak_correct": 37
        },
        "rsi": {
          "checkpoints": [
            {
              "total": 251,
              "mean_pct": 52.291666666666664,
              "sd_pp": 8.359334436557866
            },
            {
              "total": 283,
              "mean_pct": 58.958333333333336,
              "sd_pp": 13.395759532657719
            },
            {
              "total": 288,
              "mean_pct": 60.0,
              "sd_pp": 16.071551047936218
            },
            {
              "total": 298,
              "mean_pct": 62.083333333333336,
              "sd_pp": 14.855268841245485
            },
            {
              "total": 329,
              "mean_pct": 68.54166666666667,
              "sd_pp": 7.313129787167093
            }
          ],
          "best_so_far": [
            {
              "total": 251,
              "mean_pct": 52.291666666666664,
              "sd_pp": 8.359334436557866
            },
            {
              "total": 298,
              "mean_pct": 62.083333333333336,
              "sd_pp": 9.662515072736715
            },
            {
              "total": 313,
              "mean_pct": 65.20833333333333,
              "sd_pp": 12.54044383112023
            },
            {
              "total": 325,
              "mean_pct": 67.70833333333333,
              "sd_pp": 12.509641343508209
            },
            {
              "total": 342,
              "mean_pct": 71.25000000000001,
              "sd_pp": 8.550413317567436
            }
          ],
          "peak_correct": 39
        }
      },
      "usage": {
        "shared": {
          "calls": 2090,
          "tokens": 308154
        },
        "fixed": {
          "calls": 23360,
          "tokens": 3502966
        },
        "rsi": {
          "calls": 23580,
          "tokens": 3838939,
          "meta": 128596
        }
      }
    }
  }
};
